# Roteiro de testes do PCM — rodar antes de TODA publicação

## Como funciona
`build/testes/testar.py` abre a versão que vai para o ar (`dist/`) num navegador de verdade,
com uma **cópia dos dados reais** da planilha e um servidor falso que imita o Apps Script.
Nada é gravado na planilha de verdade. A CPU é deixada 4× mais lenta para simular um celular comum.

Os dados reais **não ficam no repositório** (`dados_reais.json` fica fora do projeto e no Drive,
pasta "Gassem – Atualizações do app").

## O que é testado (21 testes)
1. Entrar no app (administrador) com os dados reais
2. Trocar entre todas as abas sem travar (máx. 600 ms cada)
3. Busca na aba Peças
4. Abrir ficha de uma peça
5. Abrir 6 equipamentos e todas as sub-abas
6. Telas Mais, Usuários, Compras, LED, Checklist e Serras
7. Nova corretiva completa: equipamento pela 📋 Lista, responsáveis pela 👥 Lista
   (ordem alfabética), óleo em litros (1,5 L), baixa no estoque, registro chegando ao servidor
8. Tela não fica recarregando quando falta uma foto
9. Botão "📘 Manual do equipamento" e leitor com todas as páginas
10. Perfis: Lançar sem permissão, Lançar com permissão de cadastro, Consultar
11. Versão de computador (1366×768)
12. Aviso "Nova versão disponível → Atualizar"
13. Abrir sem internet
14. Mapa de iluminação: carregar o piso superior, criar lâmpada no inferior, alarme de defeito,
    troca com o tempo parado e permissões. Precisa do arquivo `_planta_iluminacao_abate.pdf` na pasta
    dos PDFs de teste (está no Drive, pasta "Manuais do app"; a planta NÃO pode ir para o repositório).

15. Notificações: ativar, testar e desativar

## Lista de conferência antes de publicar
- [ ] Número da versão aumentado em `v2/config.js` **e** `v2/sw.js` (iguais)
- [ ] Mesma alteração aplicada na cópia guardada PCM_Gassen_V3
- [ ] `bash build/publicar.sh "o que mudou"` → só publica se os 21 testes passarem
- [ ] Arquivo da versão salvo no Drive (pasta "Gassem – Atualizações do app")
- [ ] Depois de ~2 min: conferir no celular o aviso "Nova versão" e o número no rodapé (aba Mais)
- [ ] Se a mudança precisar do Apps Script: atualizar o script ANTES de publicar o app
- [ ] A cada nova função: acrescentar um teste para ela neste roteiro
