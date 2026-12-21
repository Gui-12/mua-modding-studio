# Banco de sons (reserva) — design

## Intenção
O usuário junta sons aos poucos (jogos, filmes, bibliotecas) em **bancos de reserva com nome** criados por ele
("Raios", "Explosões"...), fora dos arquivos dos personagens. Depois abre um desses bancos ao lado de um personagem
no Editor de áudio e leva só os que quiser aproveitar. Os bancos dos personagens não enchem de testes.

## Objetivos
- Criar, renomear e apagar bancos de reserva (uma pasta cada).
- Importar vários áudios para um banco (qualquer formato; com ou sem a janela Ajustar som).
- Ouvir, ajustar, renomear, etiquetar e apagar sons da reserva.
- Levar sons da reserva para o banco de um personagem (já em ADPCM) e trazer sons de um personagem para a reserva.

## Fora do escopo
- Ligar o som a um poder/slot (pain, impacto do poder 3...): o usuário faz isso depois, como hoje.
- Reserva compartilhada entre máquinas ou com outras pessoas.

## Anti-objetivos
- A reserva nunca altera arquivos do jogo; só "Salvar banco" do personagem grava (com backup, como hoje).
- O áudio guardado não pode perder qualidade a cada ajuste.

## Abordagens
- **A) Pasta com WAVs + ficha `banco.json`** — escolhida pelo usuário. Áudio sem perda (16 bits), nomes legíveis,
  arquivos abertos em qualquer programa; WAVs jogados na pasta pelo Windows são reconhecidos.
- B) Arquivo `.zsm` fora do jogo — reaproveitaria o código de banco, mas guarda ADPCM (perde a cada ajuste) e
  nomes viram códigos. Descartada.

## Design
- Pasta raiz: `tools/MUAStudio/banco_de_sons/<Nome do banco>/` (fora do git, entra no `.gitignore`).
- Cada som = `<nome>.wav` mono 16 bits, na taxa escolhida no ajuste (padrão 22050). Guarda o resultado do ajuste
  (já cortado/normalizado), não a fonte original.
- `banco.json` por pasta: `{"sons": {"<arquivo>.wav": {"etiquetas": [...], "origem": "...", "criado": "..."}}}`.
  WAV sem ficha aparece normalmente (ficha criada ao editar); ficha sem WAV é ignorada.
- Editor de áudio: a lista de cada lado ganha, no topo, as entradas **"Reserva: <nome>"** e
  **"+ Novo banco de reserva..."**. Um lado com reserva mostra os sons pelo nome do arquivo, duração e etiquetas.
- Com reserva aberta, a barra do lado mostra: Tocar, Ajustar..., Importar áudio..., e em Mais: Importar sem ajustar,
  Renomear, Etiquetas..., Abrir a pasta, Renomear banco, Apagar banco (pergunta), Remover (vai para a lixeira do
  Windows quando possível).
- Na reserva as alterações gravam na hora (cada som é um arquivo); não há "Salvar banco".
- **Copiar >> reserva → personagem**: pede o nome no banco (sugestão = nome do arquivo; nomes padrão do jogo como
  sugestão), converte para ADPCM e marca o banco do personagem como alterado. Mover não apaga da reserva (vira cópia).
- **Copiar >> personagem → reserva**: grava o PCM decodificado como WAV com o nome legível do som (ou o do arquivo
  interno); se o nome existir, acrescenta _2, _3. Sons estéreo (músicas) são recusados com aviso.
- Busca/filtro por texto (nome ou etiqueta) na lista do lado.
- Textos novos com tradução em `lang_en_modules.py`.

## Deixado para quem constrói
- Detalhes visuais (coluna de etiquetas, ícone das entradas de reserva) seguindo o kit de UX atual.
- Onde fica o código: módulo novo `reserva_sons.py` (sem tkinter) + ganchos em `audio_ui.py`.
