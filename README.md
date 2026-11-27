# Restore Google Takeout Metadata

**Restaura a data, a localização e a descrição das suas fotos e vídeos exportados do Google Fotos.**
**Restores the date, location and description of photos and videos exported from Google Photos.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)
![ExifTool](https://img.shields.io/badge/Powered%20by-ExifTool-orange)
[![CI](https://github.com/Elcio-Junior/restore-google-takeout-metadata/actions/workflows/ci.yml/badge.svg)](https://github.com/Elcio-Junior/restore-google-takeout-metadata/actions/workflows/ci.yml)

🇧🇷 [Português](#-português) · 🇺🇸 [English](#-english)

---

## 🇧🇷 Português

### Para que serve

Quando você exporta sua biblioteca do Google Fotos pelo **Google Takeout**, as informações mais
importantes de cada foto **não vêm dentro da foto**. A data em que ela foi tirada, a localização e a
descrição ficam num arquivo `.json` separado, ao lado de cada imagem:

```
IMG_1234.jpg
IMG_1234.jpg.supplemental-metadata.json   ← a data e o GPS estão aqui
```

Ao levar essas fotos para outro lugar (OneDrive, Windows, Apple Fotos, Immich, um HD externo...), os
aplicativos ignoram esses `.json`. O resultado:

- fotos com a **data do download** em vez da data em que foram tiradas;
- a linha do tempo **fora de ordem**, com anos de fotos amontoados num único dia;
- **sem localização** no mapa e sem as descrições que você escreveu.

Esta ferramenta resolve isso. Ela percorre a pasta extraída do Takeout, liga cada foto e vídeo ao seu
`.json` e **grava os metadados de volta dentro do próprio arquivo**, usando o
[ExifTool](https://exiftool.org). Depois disso, qualquer aplicativo de fotos mostra tudo na data e no
lugar certos.

### O que é restaurado

| Informação | Onde é gravada |
|---|---|
| Data em que a foto foi tirada | EXIF `DateTimeOriginal` e `CreateDate` (horário local) |
| Localização (GPS) | EXIF `GPSLatitude`, `GPSLongitude` e `GPSAltitude` |
| Descrição | EXIF `ImageDescription` |
| Data dos vídeos | QuickTime `CreateDate`, `ModifyDate`, `TrackCreateDate`, `MediaCreateDate` (UTC) e `Keys:GPSCoordinates` |
| Data do arquivo | data de modificação do arquivo no sistema, usada pelo OneDrive e pelo Explorer |

> **Seus dados certos são preservados.** Nas fotos, a ferramenta só **preenche o que está faltando**.
> Se uma foto já tem data ou GPS no EXIF, esse valor não é sobrescrito. Nos vídeos, a data só é gravada
> quando está ausente ou zerada (caso comum em vídeos do WhatsApp).

### Recursos

- 🖥️ **Interface gráfica** em **português e inglês**, com troca de idioma na hora.
- 🔍 **Análise antes de alterar:** mostra, pasta por pasta, quantos arquivos existem e quantos têm `.json`.
- ⚡ **Rápido:** mantém o ExifTool aberto e processa em paralelo, até o número de threads do seu
  processador. Cerca de 60 arquivos por segundo num notebook comum.
- 🧩 **Associação inteligente de `.json`**, cobrindo as variações de nome do Takeout:
  - sufixo `.supplemental-metadata` completo ou cortado (`.supp`, `.s`...);
  - duplicados numerados: `IMG.jpg(1).json` → `IMG(1).jpg`;
  - fotos editadas: `foto-editada.jpg`, `foto-edited.jpg`, `foto-editada(1).jpg` usam o `.json` da original;
  - **Live Photos** do iPhone: o `.MOV` usa o `.json` da foto `.HEIC` de mesmo nome;
  - nomes longos que o Takeout truncou.
- 🛠️ **Corrige extensões erradas:** uma imagem WebP salva como `.jpeg` ou um JPEG salvo como `.png` é
  renomeada para a extensão correta e então processada.
- 📅 **Fotos antigas:** funciona com datas anteriores a 1970 (fotos digitalizadas).
- 💾 **Retomada:** o progresso de cada pasta fica salvo. Dá para parar e continuar depois.
- ⏸️ **Fechamento seguro:** ao fechar a janela no meio do trabalho, o processamento pausa sem
  interromper nenhum arquivo em gravação, e você escolhe entre fechar, esperar terminar ou continuar.
- 📝 **Log detalhado** de cada arquivo processado, em `logs/`.
- 🧹 **Opcional:** apaga os `.json` depois de processar a pasta. Nunca apaga o `.json` de um arquivo
  que deu erro.

### Requisitos

1. **Python 3.10 ou mais novo**, com Tkinter (já incluído no instalador oficial do Python para Windows e macOS).
   No Linux: `sudo apt install python3-tk`.
2. **ExifTool**, de Phil Harvey: baixe em **[exiftool.org](https://exiftool.org)**.
   - **Windows:** extraia o pacote *Windows Executable* e coloque o `exiftool.exe` e a pasta
     `exiftool_files` **na mesma pasta deste script**. Se o arquivo vier como `exiftool(-k).exe`,
     renomeie para `exiftool.exe`.
   - **Linux/macOS:** instale pelo gerenciador de pacotes (`sudo apt install libimage-exiftool-perl`
     ou `brew install exiftool`). O script encontra o ExifTool pelo PATH.

Não há dependências Python extras: só a biblioteca padrão.

```
restore-google-takeout-metadata/
├── restore_google_takeout_metadata.py
├── takeout_restore/
├── exiftool.exe          ← Windows
└── exiftool_files/       ← Windows
```

### Como usar

1. No Google Takeout, exporte o **Google Fotos** e **extraia todos os `.zip`** na mesma pasta.
2. Baixe este repositório (*Code → Download ZIP* ou `git clone`) e execute:
   ```bash
   python restore_google_takeout_metadata.py
   ```
   Também funciona com `python -m takeout_restore`.
3. Em **Pasta do Takeout**, escolha a pasta extraída e clique em **1. Analisar**.
   Nada é alterado nesta etapa.
4. Confira a tabela. Depois, selecione pastas e clique em **2. Processar selecionadas**, ou use
   **Processar todas pendentes**.
5. Acompanhe o progresso. No final, cada pasta mostra um resumo e o log completo fica em `logs/`.

#### Colunas da tabela

| Coluna | Significado |
|---|---|
| **Arquivos** | fotos e vídeos encontrados na pasta |
| **Sem .json** | arquivos sem `.json` correspondente, que não serão alterados (veja em *Ver arquivos sem .json*) |
| **Atualizados** | arquivos que receberam metadados |
| **Já tinham** | arquivos que já tinham os dados; nada foi alterado |
| **Outros** | formatos em que só a data do arquivo pode ser ajustada (AVI, MKV, BMP...) ou `.json` sem dados |
| **Erros** | arquivos que não puderam ser processados (detalhes no log) |

### Avisos importantes

- ⚠️ **Os arquivos são alterados no próprio lugar, sem cópias.** Guarde os `.zip` originais do Takeout
  até conferir o resultado.
- 🕒 A data das fotos é gravada no **fuso horário do computador** que roda a ferramenta, como faria
  uma câmera. A dos vídeos é gravada em UTC, como manda o padrão QuickTime.
- 📄 Arquivos **sem `.json`** (por exemplo, enviados por apps de terceiros) não são alterados. A lista
  fica em *Ver arquivos sem .json*.

### Arquivos gerados

| Arquivo | Conteúdo |
|---|---|
| `logs/` | um log por execução, com o resultado de cada arquivo |
| `takeout_progress.json` | pastas já concluídas, para retomar depois |
| `takeout_settings.json` | idioma escolhido |

> 🔒 Esses arquivos contêm **nomes das suas fotos e caminhos do seu computador**. Eles já estão no
> `.gitignore`. Não os compartilhe.

### Estrutura do projeto

```
restore_google_takeout_metadata.py   lançador
takeout_restore/
├── config.py        caminhos, extensões suportadas e limites
├── models.py        FolderJob e códigos de status/resultado
├── i18n.py          traduções (carrega locales/*.json)
├── locales/         pt.json, en.json
├── exiftool.py      processos do ExifTool mantidos abertos (-stay_open) e o pool
├── matching.py      liga cada foto/vídeo ao seu .json
├── metadata.py      monta os argumentos do ExifTool e processa um arquivo
├── processor.py     processamento em segundo plano, com pausa e parada
├── settings.py      log, progresso salvo e preferências
└── gui/             interface Tkinter (janela principal e diálogo de fechamento)
tools/check_project.py   verificações rodadas pela CI
```

O núcleo (tudo fora de `gui/`) não depende de Tkinter e pode ser reaproveitado em outros programas.

### Como adicionar um idioma

1. Copie `takeout_restore/locales/en.json` para `takeout_restore/locales/<código>.json` (por exemplo, `es.json`).
2. Traduza os valores, mantendo os `{marcadores}`, e altere `language_name`.
3. Rode `python tools/check_project.py` para conferir se nenhuma chave ou marcador ficou faltando.

O novo idioma aparece automaticamente na caixa de seleção.

---

## 🇺🇸 English

### What it is for

When you export your Google Photos library with **Google Takeout**, the most important information
about each photo **is not stored inside the photo**. The date it was taken, its location and its
description come in a separate `.json` file next to each image:

```
IMG_1234.jpg
IMG_1234.jpg.supplemental-metadata.json   ← the date and GPS are here
```

When you move those photos somewhere else (OneDrive, Windows, Apple Photos, Immich, an external
drive...), apps ignore these `.json` files. The result:

- photos show the **download date** instead of the date they were taken;
- your timeline is **out of order**, with years of photos piled onto a single day;
- **no location** on the map and none of the descriptions you wrote.

This tool fixes that. It walks through the extracted Takeout folder, links every photo and video to
its `.json` and **writes the metadata back into the file itself** using
[ExifTool](https://exiftool.org). After that, any photo app shows everything at the right date and place.

### What gets restored

| Information | Where it is written |
|---|---|
| Date the photo was taken | EXIF `DateTimeOriginal` and `CreateDate` (local time) |
| Location (GPS) | EXIF `GPSLatitude`, `GPSLongitude` and `GPSAltitude` |
| Description | EXIF `ImageDescription` |
| Video date | QuickTime `CreateDate`, `ModifyDate`, `TrackCreateDate`, `MediaCreateDate` (UTC) and `Keys:GPSCoordinates` |
| File date | the file's modification date, used by OneDrive and File Explorer |

> **Correct data is preserved.** For photos, the tool only **fills in what is missing**. If a photo
> already has a date or GPS in its EXIF, that value is not overwritten. For videos, the date is only
> written when it is missing or zeroed (common in WhatsApp videos).

### Features

- 🖥️ **Graphical interface** in **English and Portuguese**, switchable on the fly.
- 🔍 **Analyze before changing anything:** shows, folder by folder, how many files exist and how many have a `.json`.
- ⚡ **Fast:** keeps ExifTool running and processes files in parallel, up to the number of threads of
  your CPU. Around 60 files per second on a regular laptop.
- 🧩 **Smart `.json` matching** for Takeout's naming quirks:
  - `.supplemental-metadata` suffix, full or truncated (`.supp`, `.s`...);
  - numbered duplicates: `IMG.jpg(1).json` → `IMG(1).jpg`;
  - edited photos: `photo-edited.jpg`, `photo-editada.jpg`, `photo-edited(1).jpg` use the original's `.json`;
  - iPhone **Live Photos**: the `.MOV` uses the `.json` of the `.HEIC` photo with the same name;
  - long names truncated by Takeout.
- 🛠️ **Fixes wrong extensions:** a WebP image saved as `.jpeg` or a JPEG saved as `.png` is renamed to
  the correct extension and then processed.
- 📅 **Old photos:** works with dates before 1970 (scanned photos).
- 💾 **Resume:** each folder's progress is saved, so you can stop and continue later.
- ⏸️ **Safe close:** closing the window mid-run pauses processing without cutting off any file being
  written, and lets you choose to close, wait until it finishes, or continue.
- 📝 **Detailed log** of every processed file, in `logs/`.
- 🧹 **Optional:** deletes the `.json` files after processing each folder. It never deletes the
  `.json` of a file that failed.

### Requirements

1. **Python 3.10 or newer**, with Tkinter (included in the official Python installer for Windows and macOS).
   On Linux: `sudo apt install python3-tk`.
2. **ExifTool** by Phil Harvey: download it from **[exiftool.org](https://exiftool.org)**.
   - **Windows:** extract the *Windows Executable* package and put `exiftool.exe` and the
     `exiftool_files` folder **in the same folder as this script**. If the file is named
     `exiftool(-k).exe`, rename it to `exiftool.exe`.
   - **Linux/macOS:** install it with your package manager (`sudo apt install libimage-exiftool-perl`
     or `brew install exiftool`). The script finds ExifTool through the PATH.

There are no extra Python dependencies: only the standard library.

```
restore-google-takeout-metadata/
├── restore_google_takeout_metadata.py
├── takeout_restore/
├── exiftool.exe          ← Windows
└── exiftool_files/       ← Windows
```

### How to use

1. In Google Takeout, export **Google Photos** and **extract every `.zip`** into the same folder.
2. Download this repository (*Code → Download ZIP* or `git clone`) and run:
   ```bash
   python restore_google_takeout_metadata.py
   ```
   `python -m takeout_restore` also works.
3. In **Takeout folder**, pick the extracted folder and click **1. Analyze**.
   Nothing is changed at this step.
4. Review the table. Then select folders and click **2. Process selected**, or use
   **Process all pending**.
5. Follow the progress. At the end, each folder shows a summary and the full log is saved in `logs/`.

The interface language follows your system on first launch and can be changed in the top-right corner.

#### Table columns

| Column | Meaning |
|---|---|
| **Files** | photos and videos found in the folder |
| **No .json** | files without a matching `.json`, which will not be changed (see *Show files without .json*) |
| **Updated** | files that received metadata |
| **Already had** | files that already had the data; nothing was changed |
| **Other** | formats where only the file date can be set (AVI, MKV, BMP...) or `.json` files with no data |
| **Errors** | files that could not be processed (details in the log) |

### Important notes

- ⚠️ **Files are modified in place, with no copies.** Keep the original Takeout `.zip` files until you
  have checked the result.
- 🕒 Photo dates are written in the **time zone of the computer** running the tool, as a camera would.
  Video dates are written in UTC, as the QuickTime standard requires.
- 📄 Files **without a `.json`** (for example, uploaded by third-party apps) are not changed. They are
  listed in *Show files without .json*.

### Generated files

| File | Contents |
|---|---|
| `logs/` | one log per run, with the result for each file |
| `takeout_progress.json` | folders already done, to resume later |
| `takeout_settings.json` | chosen language |

> 🔒 These files contain **your photo names and paths on your computer**. They are already in
> `.gitignore`. Do not share them.

### Project structure

```
restore_google_takeout_metadata.py   launcher
takeout_restore/
├── config.py        paths, supported extensions and limits
├── models.py        FolderJob and status/result codes
├── i18n.py          translations (loads locales/*.json)
├── locales/         pt.json, en.json
├── exiftool.py      long-running ExifTool processes (-stay_open) and the pool
├── matching.py      links every photo/video to its .json
├── metadata.py      builds the ExifTool arguments and processes one file
├── processor.py     background processing, with pause and stop
├── settings.py      log, saved progress and preferences
└── gui/             Tkinter interface (main window and close dialog)
tools/check_project.py   checks run by CI
```

The core (everything outside `gui/`) does not depend on Tkinter and can be reused by other programs.

### Adding a language

1. Copy `takeout_restore/locales/en.json` to `takeout_restore/locales/<code>.json` (for example, `es.json`).
2. Translate the values, keeping the `{placeholders}`, and change `language_name`.
3. Run `python tools/check_project.py` to make sure no key or placeholder is missing.

The new language shows up in the language box automatically.

---

## Créditos / Credits

- 💡 **Inspiração / Inspiration:** [Google Photos Takeout Helper](https://gist.github.com/mohit0749/734537a0a186590c18c0e070d23d576a),
  de/by [mohit0749](https://gist.github.com/mohit0749). Esse script mostrou a ideia de ler os `.json`
  do Takeout e regravar os metadados com o ExifTool. Este projeto parte dessa ideia e acrescenta
  interface gráfica, associação robusta de nomes, processamento em paralelo, retomada e operações seguras.
  *That script showed the idea of reading Takeout's `.json` files and writing the metadata back with
  ExifTool. This project builds on that idea, adding a graphical interface, robust name matching,
  parallel processing, resume support and safe operations.*
- 🧰 **[ExifTool](https://exiftool.org)**, de/by Phil Harvey: faz toda a leitura e gravação de
  metadados / *does all of the metadata reading and writing*. O ExifTool é distribuído sob a sua
  própria licença e não está incluído neste repositório. / *ExifTool is distributed under its own
  license and is not included in this repository.*

## Licença / License

[MIT](LICENSE) © 2026 Elcio Júnior
