# Git Workflow

How branches are used in `bpod-rig`.
Contributors only need [CONTRIBUTING.md](../../CONTRIBUTING.md). This page gives the full picture for maintainers.
To cut a release, see the [release process](release.md).

## Branches

| Branch         | Purpose                                                      | Who changes it                 | Merge method   |
|----------------|--------------------------------------------------------------|--------------------------------|----------------|
| `dev`          | Integration branch and GitHub default, where the work lives. | Pull requests only             | Squash         |
| `main`         | Released code. Every release tag is on `main`.               | Release merges from `dev` only | Merge commit   |
| feature branch | One change, branched from `dev`.                             | The contributor                | n/a (deleted)  |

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

## Merging a pull request

- **Into `dev`: squash-merge.**
  Each PR becomes one commit, and its message is what appears in the history, so keep it meaningful.
  Require CI to pass and at least one review first.
- **From `dev` into `main`: merge commit.**
  Never squash or rebase, so that `main` and `dev` keep a shared history.
  This is only done as part of a release.
- Delete the branch after merging.

## Keeping a branch up to date

If `dev` moves while a PR is open, merge `dev` into the branch (`git merge dev`) when it has already been reviewed, because this keeps inline review comments in place.
Rebase (`git rebase dev`) only if no review comments have been made yet and a cleaner history is wanted.
If `uv.lock` conflicts, take either side and run `uv lock`.

## Releases

See the [release process](release.md).

## Hotfixes

For an urgent fix to a released version:

1. Branch from `main` and open a PR into `main`
2. In the same PR, update `CHANGELOG.md` and bump the version
3. Merge it, then tag the new version on `main`
4. Merge `main` back into `dev` so the fix is not lost
