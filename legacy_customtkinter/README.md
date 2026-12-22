# MusicSorter

Aplicação desktop nativa para Windows (Python + `customtkinter`, dark mode) para organizar playlists destinadas à gravação de CD-Rs e exportar direto para o **CDBurnerXP**.

## Recursos

- **Dois modos de gravação com recálculo em tempo real:**
  - **CD de Áudio (Padrão):** limite de **80:00 min** (4.800 segundos).
  - **CD de Dados / MP3:** limite de **700.0 MB** (734.003.200 bytes).
- **Barra de capacidade semântica:** verde (`< 85%`), amarelo (`85%–100%`) e vermelho (`> 100%`, mostrando exatamente quanto excedeu e quantas faixas passaram do limite).
- **Download integrado (Spotify / YouTube / Busca rápida):**
  - Detecta automaticamente `spotdl` e `yt-dlp` instalados no sistema.
  - Baixa playlists inteiras preservando a ordem original, faixas avulsas ou buscas por texto, com opção de adicionar automaticamente ao CD em edição.
  - Console de log recolhível (`Ver Log ▾`) e botão **Cancelar**.
- **Tracklist fluida e reordenável:**
  - Numeração automática (`01`, `02`, ...), botões **▲ / ▼** e drag-and-drop interno pelo ícone `☰`.
  - Prévia de áudio inline (**▶ / ⏸**) direto do disco (com fallback via `ffmpeg` para `.m4a` e `.wma`).
- **Exportação direta para o CDBurnerXP:**
  - **Exportar Pasta Pronta:** copia os arquivos numerados (`01 - Musica.mp3`, `02 - Musica.mp3`...), prontos para `Ctrl+A` e arrastar no CDBurnerXP.
  - **Exportar `.m3u`**, **Exportar `.txt`** (para capa/encarte) e **Salvar / Abrir Projeto `.json`**.

## Execução rápida (sem compilar `.exe`)

Basta dar um duplo clique em:

```text
Iniciar_MusicSorter.bat
```

Na primeira execução, se `.venv` ainda não existir, ele cria o ambiente virtual e instala as dependências automaticamente.

## Instalação manual

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

> **Dica:** Para download de músicas via Spotify/YouTube, mantenha `spotdl` (e opcionalmente `yt-dlp` e `ffmpeg`) instalados no sistema. O MusicSorter os encontra automaticamente mesmo rodando dentro do `.venv`.

## Gerar executável `.exe` (PyInstaller)

```powershell
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name "MusicSorter" --collect-data customtkinter main.py
```

O executável será gerado em `dist\MusicSorter.exe`.
