# Security

Please report security problems privately, with "Report a vulnerability" on the Security tab of this repository, or directly to the maintainers. Do not open a public issue. Problems in SEB Server itself belong to the [SEB Server project](https://github.com/SafeExamBrowser/seb-server).

Helpful in a report: version or commit, which wizard (Go, Python, Node.js), the steps, and the effect. Please remove passwords, tokens and the `.env` file.

## Notes for operators

- The wizard uses HTTP. Use an SSH tunnel or a trusted network until the setup is done.
- Whoever has the setup code can configure the server. It is valid until the setup is complete.
- `.env` in the folder of the official setup holds the passwords of the database and the services. Keep it readable for root only and include it in the backup.
- Change the password of both accounts after the first login.
