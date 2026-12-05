---
name: platform-release-validation
description: Validate desktop, macOS, Windows, iOS, Android, and cross-platform packaging with evidence-based release gates.
---
# Platform release validation
Use only for platforms explicitly in scope. Establish supported OS/API/device matrix and build prerequisites. Verify clean checkout, build, package contents, install, launch, permission prompts, upgrade, data preservation, crash/restart, and uninstall where supported. Check signing/notarization/store constraints separately from local build success. Test denied permissions, offline/poor network, low storage, and process/window lifecycle when relevant. Record device/OS, exact commands, artifact hashes, observed results, and untested combinations. Never claim a platform passed based solely on compilation or generated IDE profiles.
