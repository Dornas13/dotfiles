# dotfiles

Scripts e configs locais do Vitor Dornas.

## Instalação em máquina nova

```bash
git clone https://github.com/Dornas13/dotfiles.git ~/dotfiles
cd ~/dotfiles && bash install.sh
source ~/.zshrc
```

## Conteúdo

### `local/bin/gh` — wrapper do GitHub CLI
Bloqueia operações destrutivas que não devem ser feitas por agentes de IA:
- PRs: merge, close, reopen, review, edit
- Releases: create, delete, edit
- Repos: delete, rename, transfer, archive
- Branches: delete, rename, protect
- Secrets/Variables: set, delete
- Workflows: run, enable, disable
- Issues: close, delete

Tentativas bloqueadas ficam em `~/.local/bin/gh-blocked.log`.

### `local/bin/git` — wrapper do git
Bloqueia operações destrutivas:
- `push --force` / `push -f`
- `push origin :<branch>` (deletar branch remota)
- `reset --hard`
- `clean -f`

Tentativas bloqueadas ficam em `~/.local/bin/git-blocked.log`.

## Pré-requisitos

- `gh` real em `/opt/homebrew/bin/gh`
- `git` real em `/opt/homebrew/bin/git`
- `$HOME/.local/bin` no início do `PATH`
