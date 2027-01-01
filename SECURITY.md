# Security

Tell a vulnerability in private: [open an advisory](https://github.com/qeude/lava/security/advisories/new). Please do not open an issue for it.

Say what an attacker needs, what they get, and how to see it. You get an answer within a week. Lava is kept by one person in their free time: there is no bounty, and the fix is published with your name if you wish.

Only the last release is fixed.

## What Lava expects

- It speaks plain HTTP, for a local network or a private one such as Tailscale. Do not open its port to the internet.
- The folder of the house holds its keys. Only the user that runs Lava should read it.
- A module runs with the rights of Lava: install one only if you would run any other program of its author. Lava only keeps it from touching the devices of others.
- Every account of the house can read every device and give it orders. Only administrators change the dashboards, and hear what others ask of services.
- An account shares the machine with the others: its questions, its templates, its history, its phones and its lines in the log have limits.
- Somebody who can write where the backups go can delete them. They cannot change one without it being seen when it is opened.

Something that breaks one of these, stops the server from the network, or lets somebody in without a password is a vulnerability.
