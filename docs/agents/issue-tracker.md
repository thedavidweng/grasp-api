# Issue Tracker: GitHub

- Tracker: GitHub Issues via `gh` CLI (inferred from `git remote -v`).
- Pull requests as a request surface: **no**.
- Native media attachments:

```sh
gh pr create --attach './before.png#Before' --attach './after.png#After'
gh pr comment <number> --attach './fix.png#Verified'
gh issue create --attach './repro.png#Error state'
```

When the target repository is one you cannot push to, `--attach` fails with `attaching files requires write access to the repository`. Work around it through your own fork:

1. Open a temporary draft PR or issue on your fork: `gh pr create -R <fork>/<repo> --draft --attach './after.png#Verified UI' ...`.
2. Copy the `https://github.com/user-attachments/assets/...` URLs from its body.
3. Put those URLs into the upstream PR body: `gh pr edit <number> -R <upstream>/<repo> --body-file <file>`.
4. Close the temporary fork PR or issue.

Do not commit screenshots to a branch just to link them.
