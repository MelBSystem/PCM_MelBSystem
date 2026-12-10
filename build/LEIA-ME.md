# Publicação do PCM 2

- O código-fonte fica em `v2/` (legível, para manutenção).
- `python3 build/construir.py` gera `dist/`: código compactado e embaralhado, com aviso de autoria.
- O Cloudflare Pages publica **somente** a pasta `dist/` (sem comando de build; diretório de saída: `dist`).
- Sempre rodar o construir.py antes de cada commit que altere `v2/`.

© 2026 Luiz Eduardo Borges dos Santos (MelNex). Uso licenciado.
