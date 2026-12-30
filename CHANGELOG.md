# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Setup code: every action of the wizard needs the code shown on the console of the server.
- `bootstrap/deploy.py`, used by all three versions of the wizard, with unit tests.
- Second account (`<admin>-exams`) for exams and LMS connections.
- HTTPS through Caddy, set up by the wizard on the VM image.
- `packer/scripts/provision.sh`, also usable on a plain Ubuntu 24.04 server.
- Test plan, contribution and security notes.

### Changed
- The wizard listens on `127.0.0.1` unless told otherwise.
- Field names of `POST /api/deploy` are the same in all versions, and unknown fields are refused.
- SEB Server is published on `127.0.0.1:8080` only.
- `build-appliance.yml` and `mock_seb_client.py` moved to the folders named in the README.

### Fixed
- The wizard reported success although no container was started.
- The official `.env` was overwritten. Now only placeholders and the host name are changed.
- A second setup replaced the database password and locked SEB Server out of its database.
- The systemd service did not start, and the wizard opened again after a timeout.
- The step after the setup used addresses and fields that SEB Server 3.0 does not have.
- Syntax error and wrong addresses in the simulated client.
- Packer template, Moodle test environment and workflow.

### Security
- The wizard accepted requests without any proof, also from other web sites.
- Line breaks in fields could add settings to the configuration.
- The setup passwords are removed from files, container settings and logs at the end.

### Removed
- Copies of `server.js`, `index.html` and `package.json` in the root folder.
