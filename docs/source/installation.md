# Installing `bpod-rig`

## Installing dependencies

## Setting up your Bpod software

During installation you are presented with three options for Bpod initialisation method.


### Project setup (recommended)
The recommended setup is as a *project*, or a folder that contains all of the configuration required for your instance of Bpod.

### Classic setup
This option is similar to the setup `Bpod_Gen2` (the MATLAB Bpod).


### Advanced setup
This option allows you to specify the locations of the different configurations, settings, and output directories.
This is recommended only for users with specific setups.

## Project setup
```mermaid
---
config:
    themeVariables:
        treeView:
            labelColor: white
            lineColor: white
    treeView:
        showIcons: true

---
treeView-beta
data/
    bpod/
        protocol_stage1/
            subject-123/
            subject-456/
        protocol_stage2/
protocols/
    protocol_stage1.py
    protocol_stage2.py
README.md
```