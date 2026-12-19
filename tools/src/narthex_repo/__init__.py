"""This repository's automation, as a narthex application (TASK-66).

The modules here are what the Crossgrain tasks run (`python -m
narthex_repo.<module>`); the app in `narthex_repo.app` is the surface the
automation commands share, and the ones that shell out take their external
processes as `Depends` ports so a test can swap the process for a fake.
"""
