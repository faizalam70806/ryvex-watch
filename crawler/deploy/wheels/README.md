# Optional offline build input

Leave this directory empty except for this file for a normal Docker build. For an offline build, stage only the approved binary distributions for the target platform in a clean disposable copy of this directory. See [Staging](../../docs/STAGING.md). The release archive never includes the downloaded wheels.
