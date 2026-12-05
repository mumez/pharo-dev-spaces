"Load each repository through its baseline, in st-projects.json order: #( baselineName repositoryUrl groups ).
 `get` reloads a BaselineOf already in the image (incremental builds), so changed specs are not ignored.
 Every project of st-projects.json is local: #( baselineName workingTreeUrl ). A local project already loaded is
 kept when another project references it as a dependency (e.g. github://... in a BaselineOf), so the local sources
 are not replaced by the remote ones.
 The repositoryUrl of a load is a temporary directory deleted after the build, so the Metacello registrations of
 the local projects never keep it: before loading they are set to the working trees (dropping the deleted paths an
 earlier build left in the image), and the projects being loaded are locked to this load's sources, so a dependency
 resolves to them; after loading, before the image is saved, they are set back to the working trees.
 `register` alone keeps an existing lock, so each project is unlocked first; otherwise the saved image would
 keep every local project locked at its working tree.
 This relies on Metacello lock/register scripting as fixed upstream in July 2025 (pharo-project/pharo #18377,
 #18395; broken since Pharo 10 per #14130), verified on Pharo 14 (build 788). An older base image may make it fail.
 Iceberg repositories in the (deleted) pharo-local/iceberg cache are forgotten before loading, so stale
 registrations from the base image do not break the load, and after loading, before the image is saved.
 A package modified in the image is overwritten by the loaded version: the MCMergeOrLoadWarning dialog
 would otherwise block the headless image forever. This applies to every package being loaded, including a
 deliberate in-image change to a listed project, which is intended: a build loads the sources from git.
 It does not touch a local project kept with useLoaded above, because its packages are not loaded again."
| projects localProjects localBaselineNames registerLocalProjectsAtWorkingTrees |
projects := {{PROJECTS}}.
localProjects := {{LOCAL_PROJECTS}}.
localBaselineNames := localProjects collect: [ :each | each at: 1 ].
registerLocalProjectsAtWorkingTrees := [
	localProjects do: [ :each |
		Metacello new baseline: (each at: 1); repository: (each at: 2); unlock.
		Metacello new baseline: (each at: 1); repository: (each at: 2); register ] ].
{{FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT}} asFileReference fileIn.
registerLocalProjectsAtWorkingTrees value.
projects do: [ :each | Metacello new baseline: (each at: 1); repository: (each at: 2); lock ].
projects do: [ :each |
	| preferLoadedLocalDependency |
	preferLoadedLocalDependency := [ :resolution :loaded :incoming |
		((localBaselineNames includes: loaded projectName) and: [ loaded projectName ~= (each at: 1) ])
			ifTrue: [ resolution useLoaded ]
			ifFalse: [ resolution useIncoming ] ].
	[ Metacello new
		baseline: (each at: 1);
		repository: (each at: 2);
		onUpgrade: preferLoadedLocalDependency;
		onDowngrade: preferLoadedLocalDependency;
		onConflict: preferLoadedLocalDependency;
		get;
		load: (each at: 3) ] on: MCMergeOrLoadWarning do: [ :warning | warning load ] ].
registerLocalProjectsAtWorkingTrees value.
{{FORGET_ICEBERG_CACHE_REPOSITORIES_SCRIPT}} asFileReference fileIn.
