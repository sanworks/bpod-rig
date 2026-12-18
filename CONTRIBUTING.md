# Contributing to bpod-rig

Thank you for considering a contribution to the Bpod project!

## How to contribute
1. Set up the environment as described in the [README](README.md).
2. Make a [fork](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/working-with-forks/about-forks) of the [develop branch](https://github.com/sanworks/bpod-rig/tree/dev) of `sanworks/bpod-rig`.
3. [Clone](https://docs.github.com/en/repositories/creating-and-managing-repositories/cloning-a-repository) your fork to create a local copy of it on your machine.
4. Branch a branch from `dev`, ideally starting with an issue number if there is on available (e.g. `65-example-protocols`)
5. Make any updates or additions to the code, and [commit](https://docs.github.com/en/pull-requests/committing-changes-to-your-project/creating-and-editing-commits/about-commits) the changes to your fork.
6. Add at elast a line under `## [Unreleased]` in `CHANGELOG.md` if applicable.
7. Use `just format`, `just check`, and `just test` to verify the code is good to go.
8. [Push](https://docs.github.com/en/get-started/using-git/pushing-commits-to-a-remote-repository) your updated local fork to its remote location on Github.
9. Create a [pull request](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests) that targets the `dev` branch and receive a review.
10. If approved, a maintainer will squash merge it into `dev`.


If `dev` moves while your PR is open, sync your fork's dev with `sanworks/bpod-rig` and then merge it into your branch (`git merge dev`) and resolve any conflicts locally.
If `uv.lock` conflicts, take either side and run `uv lock`.

## Branches

| Branch         | Purpose                                                        | Who changes it                 |
|----------------|----------------------------------------------------------------|--------------------------------|
| `dev`          | Integration branch and GitHub default, where the work lives.   | Pull requests only             |
| `main`         | Released code. Maintainers only.                               | Release merges from `dev` only |
| feature branch | A feature, branched from `dev`.                                | You                            |

## Important Notes About Contributing
- We request that all contributions comply with the terms specified in [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) in this folder.

- The master branch of Bpod_Gen2 contains the latest stable release. We kindly request that you submit your pull request against the 'develop' branch of Bpod_Gen2, so that we can test the code before it is added to the default software for everyone. Pull requests made against 'master' will be closed, with a request to resubmit against 'develop'. Thank you!

- We deeply appreciate the time and effort you have invested in your contribution! Please take a moment to reach out to us at admin@sanworks.io, so that our core dev team can personally thank you for being a contributing member of the Bpod community!
