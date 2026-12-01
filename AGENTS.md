# Orientações para trabalhar neste repositório

Orientação do usuário em 2026-10-23: **sempre fazer commit e manter o
repositório organizado**. O usuário também determinou realizar a revisão e
o merge das entregas concluídas, sem encerrar o trabalho apenas com o PR aberto.

- Ao concluir uma alteração, confira o diff e registre os arquivos pertinentes
  em um commit com mensagem objetiva. Preserve alterações alheias ao trabalho.
- Revise o diff e as discussões do PR, confira as validações pertinentes,
  corrija bloqueadores e faça o merge do head revisado. Depois sincronize a
  main local e prossiga o desenvolvimento. Não integre alterações com falhas
  conhecidas ou conflitos pendentes.
- Antes de cada merge, aguarde a revisão automática do **head exato** ficar
  `completed`, sem achados nem achados pendentes, e confira as threads.
  Revisão própria não substitui essa etapa. Ausência de status/check-runs
  não significa aprovação automática. Se o head mudar, valide e revise o
  novo head antes de integrar. A autorização para continuar e fazer merge
  permanece válida, respeitando esses critérios.
- Organize código em `scripts/`, `r8/`, `lab/` ou no módulo correspondente;
  documentação em `docs/` e evidências textuais em `docs/references/`.
- Atualize os índices, README, roadmap e worklog quando o estado técnico ou
  os próximos passos mudarem. Diferencie evidência observada de hipótese.
- Use hashes e revisões fixadas para análise de firmware/fontes. Não adicione
  pacotes completos de firmware, dumps privados ou dependências temporárias.
- Execute a validação pertinente à mudança. Preserve comandos/resultados
  necessários para reprodução; repita ensaios longos quando houver motivo técnico.
- Antes de encerrar, confira o commit e a árvore de trabalho e informe o que
  foi alterado, validado e o que ainda permanece pendente.

## iOSOnAnd tracker

This port's per-phone status is on the iOSOnAnd tracker (https://hackios.appaiproxy.com/device/s21-ultra-5g), repo rguisantos/S21-baremetal, phone s21-ultra-5g.
Follow the `iosonand-tracker` skill (`.claude/skills/iosonand-tracker/SKILL.md`; latest at https://hackios.appaiproxy.com/SKILL.md):
- keep `cli.mjs` outside the repo (`~/.local/share/iosonand/cli.mjs`) and read/verify its sha256 before running;
- ask the user once how tracker updates and release posts should go (`auto`, `ask`, `off` in `~/.config/iosonand/agent-prefs.json`) and update after a phone boot or release as they chose;
- always ask and show the file and caption before uploading any image or video (`--photo`, `media-upload`, `update` with files), even when updates are set to `auto`;
- never include personal data, vendor files or keys, and only claim what a log, capture or pushed doc shows.
