-- Apply as the migration owner of the dedicated Ryvex database in one transaction.
-- Web sessions hold a transaction-local digest, never an arbitrary workspace ID.
SET LOCAL search_path = pg_catalog, public, pg_temp;

CREATE OR REPLACE FUNCTION public.ryvex_actor() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  SELECT c.workspace::text FROM public.credentials c
  JOIN public.members m ON m.workspace=c.workspace
  WHERE c.digest=current_setting('ryvex.session_digest', true)
    AND c.kind=current_setting('ryvex.session_kind',true)
    AND (c.kind='session' OR (c.kind='beta' AND EXISTS (
        SELECT FROM public.identities i WHERE i.workspace=c.workspace AND NOT i.disabled AND i.subject IS NOT NULL)))
    AND c.expires>extract(epoch FROM statement_timestamp())
$$;

CREATE OR REPLACE FUNCTION public.ryvex_exchange(code_key text, new_key text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE actor text;
BEGIN
  IF new_key IS NULL OR new_key !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
  DELETE FROM public.credentials c WHERE c.digest=code_key AND c.kind='code'
    AND c.expires>extract(epoch FROM statement_timestamp()) RETURNING c.workspace INTO actor;
  IF actor IS NULL THEN RETURN false; END IF;
  INSERT INTO public.credentials (workspace,kind,digest,expires)
    VALUES (actor,'session',new_key,extract(epoch FROM statement_timestamp())+43200);
  RETURN true;
END
$$;

CREATE OR REPLACE FUNCTION public.ryvex_signout() RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  DELETE FROM public.credentials WHERE kind IN ('session','beta')
    AND workspace=public.ryvex_actor() AND digest=current_setting('ryvex.session_digest',true)
$$;

CREATE OR REPLACE FUNCTION public.ryvex_writer_lock() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  PERFORM id FROM public.registry WHERE id='pypi' FOR UPDATE;
END
$$;

-- A private edit must retain the cadence and confirmation deadlines of other
-- subscribers. Only the next due time is returned, never the subscriber list.
CREATE OR REPLACE FUNCTION public.ryvex_due(package text) RETURNS double precision
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  SELECT least(min(coalesce(p.last_good+r.cadence,extract(epoch FROM statement_timestamp())::float8)),
               min(q.confirm_at))
  FROM public.requirements q JOIN public.revisions r ON q.revision=r.id
  JOIN public.missions m ON r.mission=m.id AND r.ordinal=m.revision
  JOIN public.projects p ON p.name=q.project
  WHERE NOT m.archived AND NOT m.paused AND q.project=package
$$;

CREATE OR REPLACE FUNCTION public.ryvex_withdraw(copy_id text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE mon text;
BEGIN
  UPDATE public.publications SET state='withdrawn'
  WHERE id=copy_id AND curator=public.ryvex_actor() AND state IN ('pending','listed')
  RETURNING monitor INTO mon;
  IF NOT FOUND THEN RETURN false; END IF;
  IF mon IS NOT NULL THEN
    UPDATE public.missions SET archived=true WHERE id=mon AND owner='gallery';
    IF NOT FOUND THEN RAISE EXCEPTION 'Unexpected monitor'; END IF;
    UPDATE public.projects p SET due=least(p.manual_due,public.ryvex_due(p.name))
    WHERE p.name IN (SELECT q.project FROM public.requirements q
                     JOIN public.revisions r ON q.revision=r.id WHERE r.mission=mon);
  END IF;
  DELETE FROM public.follows WHERE publication=copy_id;
  RETURN true;
END
$$;

CREATE OR REPLACE FUNCTION public.ryvex_alias_taken(label text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  SELECT EXISTS (SELECT FROM public.members WHERE alias=label AND workspace<>public.ryvex_actor())
$$;

-- These owner views supply only publicly displayable values. The web role
-- receives neither raw responses from other people nor their login handles.
CREATE OR REPLACE VIEW public.ryvex_curators WITH (security_barrier=true) AS
 SELECT p.id,m.alias FROM public.publications p JOIN public.members m ON p.curator=m.workspace
 WHERE p.state='listed' AND m.verified AND m.alias IS NOT NULL;
CREATE OR REPLACE VIEW public.ryvex_flags WITH (security_barrier=true) AS
 SELECT DISTINCT f.change FROM public.feedback f JOIN public.changes c ON f.change=c.id
 JOIN public.revisions r ON r.id=c.revision JOIN public.publications p ON p.monitor=r.mission
 WHERE p.state='listed' AND c.kind='confirmed' AND f.choice='wrong' AND f.moderation IS NULL;
CREATE OR REPLACE VIEW public.ryvex_ranking WITH (security_barrier=true) AS
 WITH scores AS (
  SELECT m.alias, count(DISTINCT f.owner) AS total,
   count(DISTINCT f.owner) FILTER(WHERE f.choice='useful') AS score,
   count(DISTINCT c.id) FILTER(WHERE f.choice='useful') AS discoveries
  FROM public.publications p JOIN public.members m ON m.workspace=p.curator
  JOIN public.revisions r ON r.mission=p.monitor JOIN public.changes c ON c.revision=r.id
  JOIN public.feedback f ON f.change=c.id JOIN public.members voter ON voter.workspace=f.owner
  WHERE p.state='listed' AND m.verified AND m.alias IS NOT NULL AND voter.verified
   AND f.owner<>p.curator AND c.kind='confirmed' AND f.choice<>'clear' AND f.moderation IS NULL
   AND c.at BETWEEN extract(epoch FROM date_trunc('month',statement_timestamp(),'UTC'))
                AND extract(epoch FROM statement_timestamp())
   AND f.updated<=extract(epoch FROM statement_timestamp())
  GROUP BY m.alias
 ), qualified AS (SELECT * FROM scores WHERE score>=5 AND discoveries>=2)
 SELECT *,rank() OVER (ORDER BY score DESC) AS rank FROM qualified
 WHERE (SELECT count(*) FROM qualified)>=3;

ALTER TABLE public.credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.missions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.requirements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.changes ENABLE ROW LEVEL SECURITY;
-- Trusted operator only. No permissive policies for web or scheduler.
ALTER TABLE public.corrections ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.corrections FROM PUBLIC, ryvex_web, ryvex_worker;
ALTER TABLE public.notices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.follows ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.feedback ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS workspace_self ON public.workspaces;
CREATE POLICY workspace_self ON public.workspaces FOR SELECT TO ryvex_web
 USING (id=(SELECT public.ryvex_actor()));
DROP POLICY IF EXISTS member_self ON public.members;
CREATE POLICY member_self ON public.members TO ryvex_web
 USING (workspace=(SELECT public.ryvex_actor()))
 WITH CHECK (workspace=(SELECT public.ryvex_actor()) AND verified);
DROP POLICY IF EXISTS notice_self ON public.notices;
CREATE POLICY notice_self ON public.notices TO ryvex_web
 USING (owner=(SELECT public.ryvex_actor()));
DROP POLICY IF EXISTS publication_read ON public.publications;
CREATE POLICY publication_read ON public.publications FOR SELECT TO ryvex_web
 USING (state='listed' OR curator=(SELECT public.ryvex_actor()));
DROP POLICY IF EXISTS proposal ON public.publications;
CREATE POLICY proposal ON public.publications FOR INSERT TO ryvex_web
 WITH CHECK (curator=(SELECT public.ryvex_actor()) AND state='pending' AND monitor IS NULL AND published IS NULL);

DROP POLICY IF EXISTS mission_self ON public.missions;
CREATE POLICY mission_self ON public.missions TO ryvex_web
 USING (owner=(SELECT public.ryvex_actor()));
DROP POLICY IF EXISTS listed_read ON public.missions;
CREATE POLICY listed_read ON public.missions FOR SELECT TO ryvex_web USING
 (owner='gallery' AND NOT archived AND EXISTS
   (SELECT FROM public.publications p WHERE p.monitor=missions.id AND p.state='listed'));
DROP POLICY IF EXISTS revision_read ON public.revisions;
CREATE POLICY revision_read ON public.revisions FOR SELECT TO ryvex_web
 USING (EXISTS (SELECT FROM public.missions m WHERE m.id=revisions.mission));
DROP POLICY IF EXISTS revision_self ON public.revisions;
CREATE POLICY revision_self ON public.revisions TO ryvex_web
 USING (EXISTS (SELECT FROM public.missions m WHERE m.id=revisions.mission AND m.owner=(SELECT public.ryvex_actor())));
DROP POLICY IF EXISTS requirement_read ON public.requirements;
CREATE POLICY requirement_read ON public.requirements FOR SELECT TO ryvex_web
 USING (EXISTS (SELECT FROM public.revisions r WHERE r.id=requirements.revision));
DROP POLICY IF EXISTS requirement_self ON public.requirements;
CREATE POLICY requirement_self ON public.requirements TO ryvex_web
 USING (EXISTS (SELECT FROM public.revisions r JOIN public.missions m ON m.id=r.mission
                WHERE r.id=requirements.revision AND m.owner=(SELECT public.ryvex_actor())));
DROP POLICY IF EXISTS private_events ON public.events;
CREATE POLICY private_events ON public.events TO ryvex_web
 USING (EXISTS (SELECT FROM public.revisions r JOIN public.missions m ON m.id=r.mission
                WHERE r.id=events.revision AND m.owner=(SELECT public.ryvex_actor())));
DROP POLICY IF EXISTS change_read ON public.changes;
CREATE POLICY change_read ON public.changes FOR SELECT TO ryvex_web
 USING (kind='confirmed' AND EXISTS (SELECT FROM public.revisions r WHERE r.id=changes.revision));
DROP POLICY IF EXISTS change_self ON public.changes;
CREATE POLICY change_self ON public.changes TO ryvex_web
 USING (EXISTS (SELECT FROM public.revisions r JOIN public.missions m ON m.id=r.mission
                WHERE r.id=changes.revision AND m.owner=(SELECT public.ryvex_actor())));
DROP POLICY IF EXISTS follow_self ON public.follows;
CREATE POLICY follow_self ON public.follows TO ryvex_web
 USING (owner=(SELECT public.ryvex_actor()))
 WITH CHECK (owner=(SELECT public.ryvex_actor()) AND EXISTS
    (SELECT FROM public.publications p WHERE p.id=follows.publication AND p.state='listed'
      AND p.curator<>follows.owner));
DROP POLICY IF EXISTS feedback_self ON public.feedback;
CREATE POLICY feedback_self ON public.feedback TO ryvex_web
 USING (owner=(SELECT public.ryvex_actor()))
 WITH CHECK (owner=(SELECT public.ryvex_actor()) AND moderation IS NULL AND reviewed IS NULL
    AND choice IN ('useful','build_failed','wrong','clear')
    AND EXISTS (SELECT FROM public.members m WHERE m.workspace=feedback.owner AND m.verified)
    AND EXISTS (SELECT FROM public.changes c JOIN public.revisions r ON r.id=c.revision
                JOIN public.publications p ON p.monitor=r.mission JOIN public.follows f ON f.publication=p.id
                WHERE c.id=feedback.change AND c.kind='confirmed' AND p.state='listed' AND f.owner=feedback.owner));

REVOKE ALL ON FUNCTION public.ryvex_actor(), public.ryvex_exchange(text,text), public.ryvex_signout(),
 public.ryvex_writer_lock(), public.ryvex_due(text), public.ryvex_withdraw(text), public.ryvex_alias_taken(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.ryvex_actor(), public.ryvex_exchange(text,text), public.ryvex_signout(),
 public.ryvex_writer_lock(), public.ryvex_due(text), public.ryvex_withdraw(text), public.ryvex_alias_taken(text) TO ryvex_web;
GRANT SELECT ON public.registry,public.projects,public.observations,public.workspaces,
 public.ryvex_curators,public.ryvex_flags,public.ryvex_ranking TO ryvex_web;
GRANT UPDATE(due,manual_due) ON public.projects TO ryvex_web;
GRANT SELECT,UPDATE(alias) ON public.members TO ryvex_web;
GRANT SELECT,INSERT,UPDATE(name,revision,paused,archived) ON public.missions TO ryvex_web;
GRANT SELECT,INSERT,UPDATE(closed_at,awaiting_ready) ON public.revisions TO ryvex_web;
GRANT SELECT,INSERT,UPDATE(confirmed,pending,observed,confirm_at,error) ON public.requirements TO ryvex_web;
GRANT SELECT,INSERT ON public.changes,public.events,public.publications TO ryvex_web;
GRANT SELECT,INSERT,UPDATE(seen,items,decision,decided) ON public.notices TO ryvex_web;
GRANT SELECT,INSERT,UPDATE(muted),DELETE ON public.follows TO ryvex_web;
GRANT SELECT,INSERT,UPDATE(choice,updated) ON public.feedback TO ryvex_web;
GRANT USAGE ON SEQUENCE public.events_id_seq,public.changes_id_seq,public.notices_id_seq TO ryvex_web;

ALTER TABLE public.identities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.login_flows ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public.ryvex_begin_login(st text, br text, n text, invitation_key text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE ts float8 := extract(epoch FROM statement_timestamp());
BEGIN
  DELETE FROM public.login_flows WHERE expires<=ts;
  INSERT INTO public.login_flows (state,browser,nonce,invitation,expires)
    VALUES(st,br,n,invitation_key,ts+300);
END
$$;

-- Consume before the provider exchange. The writer lock is released before network I/O.
CREATE OR REPLACE FUNCTION public.ryvex_take_login(st text, br text)
RETURNS TABLE(nonce text, invitation text)
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  DELETE FROM public.login_flows f WHERE f.state=st AND f.browser=br
    AND f.expires>extract(epoch FROM statement_timestamp())
    RETURNING f.nonce::text, f.invitation::text
$$;

CREATE OR REPLACE FUNCTION public.ryvex_beta_login(subject_key text, invitation_key text, new_key text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE actor text;
DECLARE ts float8 := extract(epoch FROM statement_timestamp());
BEGIN
  IF current_setting('ryvex.session_kind',true) IS DISTINCT FROM 'beta'
    OR new_key IS NULL OR new_key !~ '^[0-9a-f]{64}$'
    OR subject_key IS NULL OR subject_key !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
  SELECT i.workspace INTO actor FROM public.identities i
    WHERE i.subject=subject_key AND NOT i.disabled
    AND NOT EXISTS (SELECT FROM public.erasures WHERE workspace=i.workspace);
  IF invitation_key IS NOT NULL THEN
    IF actor IS NOT NULL OR EXISTS (SELECT FROM public.identities WHERE subject=subject_key)
        THEN RETURN false; END IF;
    UPDATE public.identities i SET subject=subject_key
      FROM public.credentials c WHERE c.digest=invitation_key AND c.kind='invite'
      AND c.expires>ts AND c.workspace=i.workspace AND i.subject IS NULL AND NOT i.disabled
      RETURNING i.workspace INTO actor;
    IF actor IS NULL THEN RETURN false; END IF;
    DELETE FROM public.credentials WHERE workspace=actor AND kind='invite';
  END IF;
  IF actor IS NULL THEN RETURN false; END IF;
  DELETE FROM public.credentials WHERE expires<=ts;
  INSERT INTO public.credentials (workspace,kind,digest,expires) VALUES(actor,'beta',new_key,ts+43200);
  RETURN true;
END
$$;

CREATE OR REPLACE FUNCTION public.ryvex_sessions()
RETURNS TABLE(expires float8, current_browser boolean)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  SELECT c.expires,c.digest=current_setting('ryvex.session_digest',true)
  FROM public.credentials c WHERE c.workspace=public.ryvex_actor()
    AND c.kind IN ('session','beta') AND c.expires>extract(epoch FROM statement_timestamp())
  ORDER BY 2 DESC,1 DESC
$$;

CREATE OR REPLACE FUNCTION public.ryvex_end_sessions(keep_current boolean)
RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  DELETE FROM public.credentials c WHERE c.workspace=public.ryvex_actor()
    AND (NOT keep_current OR c.digest<>current_setting('ryvex.session_digest',true))
$$;

REVOKE ALL ON FUNCTION public.ryvex_begin_login(text,text,text,text),public.ryvex_take_login(text,text),
  public.ryvex_beta_login(text,text,text),public.ryvex_sessions(),public.ryvex_end_sessions(boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.ryvex_begin_login(text,text,text,text),public.ryvex_take_login(text,text),
  public.ryvex_beta_login(text,text,text),public.ryvex_sessions(),public.ryvex_end_sessions(boolean) TO ryvex_web;

ALTER TABLE public.erasures ENABLE ROW LEVEL SECURITY;
CREATE OR REPLACE FUNCTION public.ryvex_request_erasure(confirmation text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE actor text := public.ryvex_actor();
DECLARE ts float8 := extract(epoch FROM statement_timestamp());
BEGIN
  IF actor IS NULL OR actor IN ('gallery','local') OR NOT EXISTS (
    SELECT FROM public.members m JOIN public.credentials c ON c.workspace=m.workspace
    WHERE m.workspace=actor AND m.handle=confirmation
      AND c.digest=current_setting('ryvex.session_digest',true)
      AND c.expires>ts+42600) THEN RETURN false; END IF;
  IF EXISTS (SELECT FROM public.publications WHERE curator=actor AND state IN ('pending','listed'))
     OR EXISTS (SELECT FROM public.missions WHERE owner=actor AND NOT archived AND NOT paused)
    THEN RETURN false; END IF;
  INSERT INTO public.erasures(workspace,requested) VALUES(actor,ts);
  UPDATE public.members SET verified=false, alias=NULL WHERE workspace=actor;
  UPDATE public.identities SET disabled=true WHERE workspace=actor;
  DELETE FROM public.follows WHERE owner=actor;
  DELETE FROM public.credentials WHERE workspace=actor;
  RETURN true;
END
$$;
REVOKE ALL ON FUNCTION public.ryvex_request_erasure(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.ryvex_request_erasure(text) TO ryvex_web;

-- Bound each rolling window to one row per operation per member. Anonymous
-- visitors share aggregate ceilings. No IP addresses are stored.
ALTER TABLE public.request_windows ENABLE ROW LEVEL SECURITY;
CREATE OR REPLACE FUNCTION public.ryvex_retry_after(wait_kind text) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE caller text := public.ryvex_actor();
DECLARE bucket text;
DECLARE cap integer;
DECLARE ticks double precision[];
DECLARE ts double precision;
DECLARE previous json;
BEGIN
  IF wait_kind IN ('login','callback') THEN caller:=NULL; END IF;
  bucket:=coalesce(caller,'guest');
  cap:=CASE wait_kind WHEN 'login' THEN 36 WHEN 'callback' THEN 72
      WHEN 'export' THEN 3 WHEN 'write' THEN 120 WHEN 'stream' THEN 30
      WHEN 'compare' THEN 24 ELSE NULL END;
  IF cap IS NULL THEN RAISE EXCEPTION 'Unknown limit'; END IF;
  INSERT INTO public.request_windows(scope,action,hits,updated)
    VALUES(bucket,wait_kind,'[]',extract(epoch FROM clock_timestamp()))
    ON CONFLICT(scope,action) DO NOTHING;
  SELECT hits INTO previous FROM public.request_windows
    WHERE scope=bucket AND action=wait_kind FOR UPDATE;
  ts:=extract(epoch FROM clock_timestamp());
  ticks:=ARRAY(SELECT x::float8 FROM json_array_elements_text(previous) AS a(x)
               WHERE x::float8>ts-60 ORDER BY x::float8);
  IF cardinality(ticks)>=cap THEN
    RETURN greatest(1,ceil(ticks[1]+60-ts)::integer);
  END IF;
  UPDATE public.request_windows SET hits=to_json(array_append(ticks,ts)),updated=ts
    WHERE scope=bucket AND action=wait_kind;
  RETURN 0;
END
$$;
REVOKE ALL ON FUNCTION public.ryvex_retry_after(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.ryvex_retry_after(text) TO ryvex_web;
