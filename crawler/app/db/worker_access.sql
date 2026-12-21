-- Applied by ryvex_app in the same transaction as the web policies.
-- The scheduler evaluates across workspaces, without member or credential access.
GRANT SELECT ON public.registry,public.projects,public.observations,public.missions,public.revisions,
 public.requirements,public.changes,public.follows,public.publications,public.notices TO ryvex_worker;
GRANT SELECT(id) ON public.events TO ryvex_worker;
GRANT UPDATE(heartbeat,not_before) ON public.registry TO ryvex_worker;
GRANT UPDATE(manual_due,due,lease,token,attempts,backoff,disabled,latest,last_good,last_error,serial,etag,payload)
 ON public.projects TO ryvex_worker;
GRANT UPDATE(awaiting_ready) ON public.revisions TO ryvex_worker;
GRANT UPDATE(confirmed,pending,observed,confirm_at,error) ON public.requirements TO ryvex_worker;
GRANT INSERT ON public.observations,public.changes,public.events,public.notices TO ryvex_worker;
GRANT UPDATE(items,seen) ON public.notices TO ryvex_worker;
GRANT USAGE ON SEQUENCE public.observations_id_seq,public.events_id_seq,public.changes_id_seq,
 public.notices_id_seq TO ryvex_worker;

DROP POLICY IF EXISTS schedule_missions ON public.missions;
CREATE POLICY schedule_missions ON public.missions FOR SELECT TO ryvex_worker USING (true);
DROP POLICY IF EXISTS schedule_revisions ON public.revisions;
CREATE POLICY schedule_revisions ON public.revisions TO ryvex_worker USING (true);
DROP POLICY IF EXISTS schedule_requirements ON public.requirements;
CREATE POLICY schedule_requirements ON public.requirements TO ryvex_worker USING (true);
DROP POLICY IF EXISTS schedule_changes ON public.changes;
CREATE POLICY schedule_changes ON public.changes TO ryvex_worker USING (true);
DROP POLICY IF EXISTS schedule_events ON public.events;
CREATE POLICY schedule_events ON public.events TO ryvex_worker USING (true);
DROP POLICY IF EXISTS schedule_notices ON public.notices;
CREATE POLICY schedule_notices ON public.notices TO ryvex_worker USING (true);
DROP POLICY IF EXISTS schedule_follows ON public.follows;
CREATE POLICY schedule_follows ON public.follows FOR SELECT TO ryvex_worker USING (NOT muted);
DROP POLICY IF EXISTS schedule_publications ON public.publications;
CREATE POLICY schedule_publications ON public.publications FOR SELECT TO ryvex_worker USING (state='listed');

-- No caller-supplied account ID. The only possible target is the eldest confirmed
-- request in the owner's queue. Retain independent forks and shared source facts.
CREATE OR REPLACE FUNCTION public.ryvex_purge_next() RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE victim text;
DECLARE pubs text[];
DECLARE missions_to_remove text[];
DECLARE revs text[];
BEGIN
  PERFORM id FROM public.registry WHERE id='pypi' FOR UPDATE;
  DELETE FROM public.request_windows WHERE updated < extract(epoch FROM statement_timestamp())-120;
  DELETE FROM public.login_flows WHERE expires <= extract(epoch FROM statement_timestamp());
  DELETE FROM public.credentials WHERE expires <= extract(epoch FROM statement_timestamp());
  SELECT e.workspace INTO victim FROM public.erasures e
    ORDER BY e.requested,e.workspace LIMIT 1 FOR UPDATE;
  IF NOT FOUND THEN RETURN false; END IF;
  IF victim IN ('local','gallery')
    OR NOT EXISTS (SELECT FROM public.members WHERE workspace=victim)
    OR EXISTS (SELECT FROM public.missions WHERE owner=victim AND NOT archived AND NOT paused)
    OR EXISTS (SELECT FROM public.publications p LEFT JOIN public.missions m ON p.monitor=m.id
               WHERE p.curator=victim AND (p.state IN ('pending','listed') OR
                  (p.monitor IS NOT NULL AND (m.id IS NULL OR m.owner<>'gallery' OR NOT m.archived))))
    THEN RAISE EXCEPTION 'Account not eligible for cleanup'; END IF;
  pubs:=ARRAY(SELECT id FROM public.publications WHERE curator=victim);
  missions_to_remove:=ARRAY(SELECT id FROM public.missions WHERE owner=victim
    OR (owner='gallery' AND id IN (SELECT monitor FROM public.publications WHERE curator=victim)));
  revs:=ARRAY(SELECT id FROM public.revisions WHERE mission=ANY(missions_to_remove));
  DELETE FROM public.notices WHERE owner=victim;
  IF cardinality(pubs)>0 THEN
    WITH changed AS (
        SELECT n.id,coalesce(json_agg(x.item ORDER BY x.pos) FILTER
          (WHERE NOT coalesce(x.item->>'public'='true' AND x.item->>'mission'=ANY(pubs),false)),
          '[]'::json) AS kept
        FROM public.notices n CROSS JOIN LATERAL json_array_elements(n.items) WITH ORDINALITY x(item,pos)
        GROUP BY n.id HAVING bool_or(x.item->>'public'='true' AND x.item->>'mission'=ANY(pubs))
    ), trimmed AS (
        UPDATE public.notices SET items=changed.kept FROM changed
        WHERE notices.id=changed.id AND json_array_length(changed.kept)>0
    ) DELETE FROM public.notices USING changed
        WHERE notices.id=changed.id AND json_array_length(changed.kept)=0;
  END IF;
  DELETE FROM public.feedback WHERE owner=victim OR change IN
      (SELECT id FROM public.changes WHERE revision=ANY(revs));
  DELETE FROM public.follows WHERE owner=victim OR publication=ANY(pubs);
  DELETE FROM public.publications WHERE curator=victim;
  DELETE FROM public.events WHERE revision=ANY(revs);
  DELETE FROM public.changes WHERE revision=ANY(revs);
  DELETE FROM public.requirements WHERE revision=ANY(revs);
  DELETE FROM public.revisions WHERE mission=ANY(missions_to_remove);
  DELETE FROM public.missions WHERE id=ANY(missions_to_remove);
  DELETE FROM public.credentials WHERE workspace=victim;
  DELETE FROM public.identities WHERE workspace=victim;
  DELETE FROM public.request_windows WHERE scope=victim;
  DELETE FROM public.erasures WHERE workspace=victim;
  DELETE FROM public.members WHERE workspace=victim;
  DELETE FROM public.workspaces WHERE id=victim;
  RETURN true;
END
$$;
REVOKE ALL ON FUNCTION public.ryvex_purge_next() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.ryvex_purge_next() TO ryvex_worker;
