# tailor-resume

> Factory: harness OpenCode or Claude Code, router `poteto-skill` (`/poteto-mode` in Claude). Flow: `new-feature` → `evidence-driven-testing` (fail first, then pass) → PR with evidence. Prose: `unslop`. Forbidden: commit to `main`, `--force`, merge without explicit request. Everything below still applies. Reply to Felipe in pt-BR.

Gerador de currículos tailored + ATS-friendly (Markdown → PDF). Modo único: completo.

## Ordem de leitura (sempre, antes de qualquer geração)

1. `START.md` — processo completo, regras e checklist. Leitura obrigatória.
2. `in/profile.md` — perfil base da pessoa (seed). Se não existir, copiar de `in/profile.EXAMPLE.md` e preencher. Se `in/base/` tiver currículos antigos, consolidar os fatos de todos eles junto com o seed.
3. `in/job.md` — vaga alvo atual. Ou a vaga colada no chat.
4. `out/` — currículos já gerados (referência de formulação). Ler os 10 `.md` mais novos ou buscar por afinidade com a vaga; o mais aderente vira ponto de partida de estilo. Fatos valem sempre de `in/profile.md` + `in/base/`. `out/` vazio = partir só do seed.

## Regras inegociáveis

- Veracidade absoluta: nunca inventar cargo, empresa, data, métrica, tecnologia, certificação ou idioma.
- Idioma final = idioma da vaga.
- Saída sempre dupla: `out/<NomeDoCandidato>_<Cargo>.md` + `.pdf` via `scripts/md_resume_to_pdf.py` — sempre o nome do candidato, nunca o nome da empresa, para não ficar na cara que é tailored, inclusive no arquivo que sobe nos formulários. Nunca entregar só o `.md`.
- Cover letter só quando pedida: seguir `START.md` seção 8, salvar `out/<NomeDoCandidato>_<Cargo>_CoverLetter.md` + `.pdf`.
- Todo output vem com: match score (alvo 80%+), keywords faltantes/adicionadas e check de requisitos eliminatórios.
- 1 página preferencial, ATS-safe: sem tabelas, colunas, ícones, fotos, emojis. Cabeçalhos padrão. Cover letter: 1 página, 250–350 palavras, sem bullets.
- Nunca sobrescrever arquivos em `out/`; iterar com sufixo `_v2`, `_v3`.
- Links: todo site/URL do currículo é link clicável no PDF, incluindo a linha de contato (ex.: `[linkedin.com/in/<usuario>](https://www.linkedin.com/in/<usuario>/)`), sites de projetos e portfólio. Texto visível limpo e legível, sem sintaxe Markdown crua; conferir as anotações `/URI` do PDF gerado antes de entregar.
- Resumo profissional: posicionamento sem o tempo total de experiência (regra do Felipe em 2026-11-23 — sem "21 anos" nem outros totais de anos no resumo; as datas dos cargos continuam). Manter a frase, só tirar o tempo.

## Comandos

```bash
pip install -r requirements.txt
python3 scripts/md_resume_to_pdf.py "out/ARQUIVO.md" "out/ARQUIVO.pdf"
```

## Privacidade (repo público)

Nunca versionar dados reais: `in/profile.md`, `in/job.md` e `out/` estão no `.gitignore`. Só os `*.EXAMPLE.md` são commitados.
