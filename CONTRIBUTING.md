# Contributing

1. Create a branch, change the code, and open a pull request against `main`.
2. Rules for input and deployment belong into `bootstrap/deploy.py`. The three wizards only pass requests on.
3. Run the checks:

   ```bash
   python3 -m unittest discover -s tests
   flake8 python-installer bootstrap ci tests --max-line-length=120 --ignore=E501,W503
   shellcheck packer/scripts/*.sh ci/*.sh
   (cd go-installer && gofmt -s -l . && go vet ./...)
   node --check nodejs-installer/server.js
   (cd packer && packer init . && packer fmt -check . && packer validate .)
   ```

4. Every fixed bug gets a unit test where possible, and a case in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).
5. Describe the change in `CHANGELOG.md`.

Contributions are published under the GPL v3 or later.
