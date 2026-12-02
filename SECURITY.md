# ClipCrop security

Use the repository's private vulnerability reporting channel if the maintainer has enabled it. Otherwise, contact the maintainer privately through the channel listed on the project page. Use the public issue tracker for ordinary bugs.

Include the affected version, operating system, steps to reproduce with synthetic records, and the impact. Remove passphrases, owner keys, certificates, workspace ZIPs, unpublished content, and personal account data from reports and screenshots.

The dashboard is designed for the workspace owner's trusted machine. Serve it on loopback HTTPS. Owner approval uses the enrolled key and a confirmation tied to the current deliverables. Filesystem or terminal access at the owner's privilege is outside that boundary. Keep the encrypted owner key outside the workspace. [Authorization model](docs/AUTHORIZATION.md)
