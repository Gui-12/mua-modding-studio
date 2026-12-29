# Editor de Imagem — presets, misturador de canais e Corresponder cor

Data: 2026-12-16 · Estado: aprovado · Tamanho: mudança pequena

**Para quê:** reusar misturas de cor e levar o tom de uma imagem para outra (HUDs, ícones, texturas) sem refazer à mão.

**Misturador de canais:** três saídas × (R, G, B, constante), -200..200%, monocromático, prévia e presets prontos.

**Presets:** linha Preset / Salvar... / Excluir no `Form` de todos os ajustes, filtros e efeitos de camada. Guardados em
`imagem/presets.json` (fora do git). Nome repetido pergunta antes de substituir; os prontos não são alterados nem excluídos.

**Corresponder cor:** origem = outra camada, outra aba, arquivo ou cores guardadas num preset. Controles: luminosidade,
intensidade da cor, atenuar, neutralizar. Transparência não conta; com seleção, mede e aplica só dentro dela.

**Abordagens:** média e desvio em Lab (escolhida: suave, e as cores da origem cabem num preset) × histograma completo
(mais fiel, mas cria manchas em imagens pequenas) × trocar uma cor por outra (fora do escopo).
