# MusicSorter (MS-80)

Aplicação desktop nativa para Windows em Python (`pywebview` + **Microsoft Edge WebView2**, 100% local/offline, janela *frameless*) para organizar playlists destinadas à gravação de CD-Rs e exportar direto para o **CDBurnerXP**.

> A versão anterior em `CustomTkinter` está preservada integralmente em [`legacy_customtkinter/`](./legacy_customtkinter).

## Recursos

- **Dois modos de gravação com recálculo em tempo real:**
  - **CD de Áudio (Padrão):** limite de **80:00 min** (4.800 segundos).
  - **CD de Dados / MP3:** limite de **700.0 MB** (734.003.200 bytes).
- **Chassi de Hardware (OP-1 Field / TP-7) + Visor OLED Dot-Matrix:**
  - Grade modular usinada em porcelana/alumínio (`FIELD`) ou carvão anodizado (`XY`), com troca instantânea via CSS Custom Properties (`~22 ms`).
  - **4 encoders rotativos funcionais (`MODE`, `FORMAT`, `RATE`, `FINISH`)** com arraste, *scroll wheel*, *detents* táteis (`~60 ms`) e *blink* curto no visor OLED.
  - **Teclas físicas com glifos em encaixes rebaixados** (`2px` de curso ao pressionar, serigrafia externa, LEDs dedicados, ações secundárias `.json`/`.txt`/`.m3u` agrupadas em `PROJ` e `FILE`, e `EXPORT` como única tecla laranja TE).
  - **Lista enxuta de 3 colunas (`NO`, `TRACK`, `TIME`)** emoldurada em bezel; tamanho (`MB`), formato e progresso da faixa selecionada aparecem em Dot-Matrix `5×7` no visor Master.
  - Prévia de áudio inline (**▶ / ■** ou duplo clique / `Espaço`) com barra de progresso em tempo real e *seek* clicável.
- **Lista Virtualizada de Alta Performance:**
  - Renderiza apenas os nós visíveis no viewport (~28 elementos no DOM), mantendo scroll e *drag-reorder* fluidos mesmo com **500+ faixas**.
  - Suporte a **arrastar e soltar arquivos e pastas direto do Windows Explorer** + ingestão assíncrona multi-thread (a UI nunca congela ao adicionar 100+ músicas).
- **Download integrado (Spotify / YouTube / Busca rápida):**
  - Detecta automaticamente `spotdl` e `yt-dlp` instalados no sistema.
- **Exportação direta para o CDBurnerXP:**
  - **Exportar Pasta Pronta**, **`.m3u`**, **`.txt`** (encarte) e **Salvar / Abrir Projeto `.json`**.

## Execução rápida (sem compilar `.exe`)

Duplo clique em:

```text
Iniciar_MusicSorter.bat
```

## Gerar executável `.exe` (PyInstaller)

```powershell
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name "MusicSorter" --add-data "web;web" main.py
```

O executável será gerado em `dist\MusicSorter.exe`.
