# Contributing to bpod-rig

## Branches

| Branch         | Purpose                                                        | Who changes it                 |
|----------------|----------------------------------------------------------------|--------------------------------|
| `dev`          | Integration branch and GitHub default, where the work lives.   | Pull requests only             |
| `main`         | Stable, released code. Used to build each release.             | Release merges from `dev` only |
| feature branch | One change, branched from `dev`.                               | You                            |

```mermaid
gitGraph
    commit id: "0.0.2" tag: "0.0.2"
    branch dev
    checkout dev
    commit id: "dev work"
    branch feature_65
    checkout feature_65
    commit id: "change"
    commit id: "review fixes"
    checkout dev
    merge feature_65 id: "squash merge"
    branch bugfix_70
    checkout bugfix_70
    commit id: "fix"
    checkout dev
    merge bugfix_70 id: "squash merge "
    checkout main
    merge dev id: "release merge" tag: "0.0.3"
    branch hotfix
    checkout hotfix
    commit id: "urgent fix"
    checkout main
    merge hotfix tag: "0.0.4"
    checkout dev
    merge main id: "back-merge"
```

## Making a change

```mermaid
flowchart LR
    A["Branch from dev"] --> B["Commit"]
    B --> C["just format<br>just check<br>just test"]
    C --> D["Open PR into dev"]
    D --> E{"CI green<br>and approved?"}
    E -- no --> B
    E -- yes --> F["Squash-merge"]
    F --> G["Delete branch"]
```

1. Set up the environment as described in the [README](README.md).
2. Branch from an up-to-date `dev`.
   Name the branch after the issue it addresses and a short description, for example `65-example-protocols`:
   ```
   git switch dev && git pull
   git switch -c 65-example-protocols
   ```
3. Make your change in small commits.
4. Before pushing, run:
   ```
   just format    # ruff format + autofix
   just check     # formatting, ruff and pyright
   just test      # tests that don't need hardware
   ```
5. Push and open a pull request into `dev`. Link the issue with `Closes #65`.
6. CI (`pr-test.yml`) runs ruff, pyright and pytest on Ubuntu, Windows and macOS.
   Every job must pass before merging.
7. Get a review, then **squash-merge** into `dev`.
   Keep the squashed commit message meaningful: it is what appears in the history.

If `dev` moves while your PR is open, update your branch with `git merge dev` (if you have received a review, as this will maintain inline comment locations) or `git rebase dev` (if no review comments have been made and you want to keep your branch a bit cleaner), then resolve conflicts locally.
If `uv.lock` conflicts, take either side and run `uv lock` to regenerate it.

### Testing against another bpod-core

A scheduled workflow (`latest-bpod-core.yml`) does the "latest" check every morning and opens an issue titled *Tests fail against latest bpod-core* when it breaks.

To check your work against `bpod-core`  without touching your `.venv`:

```
just test-core                 # latest PyPI release, including pre-releases
just test-core 0.1.0a14        # a specific PyPI version
just test-core develop         # a branch of int-brain-lab/bpod-core
just test-core --help          # more examples
```

## Releasing

```mermaid
flowchart LR
    A["dev is green"] --> B["Bump version<br>(PR into dev)"]
    B --> C["PR: dev into main"]
    C --> D["Merge commit<br>(not squash)"]
    D --> E["Tag release on main"]
```

1. Make sure `dev` is green and contains everything for the release.
2. Bump the version in `pyproject.toml` through a normal PR into `dev`.
3. Open a PR from `dev` into `main`.
4. **Merge it with a merge commit. Do not squash or rebase.**
5. Tag the release on `main` (using SemVer e.g. `0.0.3`).

## Hotfixes

For an urgent fix to a released version, branch from `main`, open a PR into `main`, and tag a release.
Then merge `main` back into `dev` so the fix isn't lost.
