# -*- coding: utf-8 -*-
"""
Restaurar metadados do Google Takeout (com interface)
Restore Google Takeout metadata (with a GUI)

PT:
  1. Escolha a pasta extraída do Takeout e clique em "Analisar".
     O programa conta, pasta por pasta, quantos arquivos existem e quantos têm .json.
  2. Selecione uma ou mais pastas e clique em "Processar selecionadas",
     ou use "Processar todas pendentes" para ir uma atrás da outra.
  3. Acompanhe o progresso na tela. Tudo fica registrado num arquivo de log
     na pasta "logs", ao lado deste script.
  Os arquivos são corrigidos no próprio lugar (sem cópias). Guarde os .zip do
  Takeout até conferir o resultado.

EN:
  1. Pick the extracted Takeout folder and click "Analyze".
     The program counts, folder by folder, how many files exist and how many have a .json.
  2. Select one or more folders and click "Process selected",
     or use "Process all pending" to go through them one after another.
  3. Follow the progress on screen. Everything is recorded in a log file
     in the "logs" folder, next to this script.
  Files are fixed in place (no copies). Keep the Takeout .zip files until you
  have checked the result.

O idioma da tela pode ser trocado no canto superior direito. /
The interface language can be changed in the top-right corner.

Requisitos / Requirements: Python 3.9+ e/and ExifTool (no PATH ou na mesma pasta deste
script / in the PATH or in the same folder as this script).
"""

import json
import locale
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

# ---------- CONFIGURAÇÃO PADRÃO (dá para mudar na tela) ----------
PASTA_PADRAO = os.path.join(os.path.expanduser("~"), "Videos", "Google Fotos", "Takeout")
# ------------------------------------------------------------------

# Processos em paralelo: no máximo o número de threads do processador (teto de 16, mais que isso
# não ajuda); o padrão deixa 2 threads livres para a interface e o resto do Windows.
THREADS_PC = os.cpu_count() or 4
PROCESSOS_MAX = max(1, min(THREADS_PC, 16))
PROCESSOS_PADRAO = max(1, min(PROCESSOS_MAX, THREADS_PC - 2))

PASTA_SCRIPT = os.path.dirname(os.path.abspath(__file__))
ARQUIVO_PROGRESSO = os.path.join(PASTA_SCRIPT, "progresso_takeout.json")
ARQUIVO_CONFIG = os.path.join(PASTA_SCRIPT, "config_takeout.json")

FOTOS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".webp", ".tif", ".tiff", ".dng"}
VIDEOS = {".mp4", ".mov", ".m4v", ".3gp"}
SO_DATA_ARQUIVO = {".avi", ".mkv", ".wmv", ".mpg", ".mpeg", ".bmp"}  # ExifTool não grava nesses
MIDIAS = FOTOS | VIDEOS | SO_DATA_ARQUIVO

SUFIXO_SUPLEMENTAR = "supplemental-metadata"
SUFIXOS_EDITADO = ("-editado", "-editada", "-edited")

# Resultado de cada arquivo
CHAVES = ("atualizado", "ja_tinha", "so_data", "sem_dados", "erro")

# Status de cada pasta (códigos; o texto na tela vem de TEXTOS)
CONCLUIDAS = ("concluida", "concluida_erros")
PASTA_PRINCIPAL = "."  # nome interno da pasta raiz


# ======================================================================
#  Idiomas / Languages
# ======================================================================

IDIOMAS = {"pt": "Português", "en": "English"}

TEXTOS = {
    "pt": {
        "app_titulo": "Restaurar metadados do Google Takeout",
        "idioma": "Idioma:",
        "pasta_takeout": "Pasta do Takeout:",
        "escolher": "Escolher...",
        "analisar": "1. Analisar",
        "processos": "Processos em paralelo:",
        "processos_max": "(máx. {max}: este PC tem {threads} threads)",
        "apagar_json": "Apagar os .json depois de processar a pasta",
        "col_pasta": "Pasta",
        "col_total": "Arquivos",
        "col_sem_json": "Sem .json",
        "col_atualizado": "Atualizados",
        "col_ja_tinha": "Já tinham",
        "col_outros": "Outros",
        "col_erro": "Erros",
        "col_status": "Status",
        "proc_sel": "2. Processar selecionadas",
        "proc_todas": "Processar todas pendentes",
        "parar": "Parar",
        "limpar": "Limpar",
        "ver_sem_json": "Ver arquivos sem .json",
        "abrir_logs": "Abrir pasta de logs",
        "progresso": "Progresso",
        "pasta_atual_vazia": "Pasta atual: -",
        "geral_vazio": "Geral: -",
        "pasta_atual_pos": "Pasta atual ({pos}/{total}): {rel}",
        "pasta_atual_prog": "Pasta atual: {rel}  —  {feitos}/{n}",
        "geral_prog": "Geral: {feitos}/{total} arquivos ({pct}%)",
        "geral_ritmo": "  |  {ritmo:.1f} arquivos/s  |  falta ~{falta}",
        "resumo": "{pastas} pastas  |  {total} arquivos  |  {sem} sem .json  |  "
                  "{feitas} pastas concluídas",
        "pasta_principal": "(pasta principal)",
        "st_pendente": "Pendente",
        "st_processando": "Processando...",
        "st_concluida": "Concluída",
        "st_concluida_erros": "Concluída com erros",
        "st_interrompida": "Interrompida",
        "st_antes": "antes",
        "log_salvo_em": "Log detalhado sendo salvo em: {caminho}",
        "idioma_trocado": "Idioma da tela: Português",
        "tela_limpa": "--- Tela limpa pelo usuário ---",
        "pasta_nao_encontrada_t": "Pasta não encontrada",
        "pasta_nao_encontrada": "A pasta não existe:\n{raiz}",
        "analisando": "Analisando {raiz} ...",
        "resultado_analise": "--- Resultado da análise ---",
        "analise_pasta": "{rel}: {total} arquivos, {sem} sem .json",
        "sem_json_item": "    sem .json: {nome}",
        "analise_ok": "Análise concluída em {dur:.1f} s: {pastas} pastas, {total} arquivos, "
                      "{sem} sem .json.",
        "ja_concluidas": "{n} pastas já tinham sido concluídas numa execução anterior.",
        "aviso_sem_json": "Arquivos sem .json não serão alterados. Veja a lista em "
                          "'Ver arquivos sem .json'.",
        "sem_json_titulo": "Arquivos sem .json ({n})",
        "nenhum_sem_json": "Nenhum arquivo sem .json.",
        "nenhuma_pasta_t": "Nenhuma pasta",
        "nenhuma_pasta": "Selecione uma ou mais pastas na tabela.",
        "nada_analisado_t": "Nada analisado",
        "nada_analisado": "Clique em \"1. Analisar\" primeiro.",
        "nada_fazer_t": "Nada a fazer",
        "nada_fazer": "Todas as pastas já foram concluídas.",
        "exiftool_nao_t": "ExifTool não encontrado",
        "exiftool_nao": "Coloque o exiftool.exe na mesma pasta deste script ou no PATH.",
        "iniciando": "Iniciando: {pastas} pastas, {total} arquivos, {n} processos em paralelo.",
        "parando": "Parando... os arquivos em andamento vão terminar primeiro.",
        "pasta_inicio": "▶ Pasta {pos}/{total}: {rel} ({n} arquivos com .json)",
        "erro_arquivo": "   ERRO {nome}: {detalhe}",
        "mais_erros": "   ...mais erros nesta pasta; veja o arquivo de log.",
        "json_apagados": "   {n} arquivos .json apagados.",
        "resumo_pasta": "{icone} {rel}: {feitos} arquivos em {tempo}  |  atualizados {atualizado}  |  "
                        "já tinham {ja_tinha}  |  só data do arquivo {so_data}  |  "
                        "sem dados {sem_dados}  |  erros {erro}",
        "sem_json_nao_alterados": "   {n} arquivos sem .json não foram alterados.",
        "parado_usuario": "Parado pelo usuário após {tempo}. Dá para continuar depois com "
                          "'Processar todas pendentes'.",
        "tudo_pronto": "Tudo pronto em {tempo}.",
        "fechando": "Fechando o programa...",
        "erro_inesperado": "Erro inesperado (detalhes no arquivo de log):",
        "forcar_t": "Forçar fechamento",
        "forcar": "O programa está esperando o processamento terminar para fechar.\n\n"
                  "Quer forçar o fechamento agora? O arquivo que estiver sendo gravado "
                  "neste instante pode ficar incompleto.",
        "forcado_log": "Fechamento forçado pelo usuário.",
        "pausado_log": "⏸ Pausado: os arquivos que já estavam sendo gravados vão terminar; "
                       "nenhum arquivo novo será iniciado.",
        "encerrando_log": "Encerrando: esperando os arquivos em andamento terminarem para fechar. "
                          "Dá para continuar depois com 'Processar todas pendentes'.",
        "aguardando_log": "▶ Continuando. O programa fecha sozinho quando terminar.",
        "continuando_log": "▶ Continuando o processamento.",
        "pausa_titulo": "Processamento pausado",
        "pausa_texto": "O processamento foi pausado.\n\n"
                       "{ativos} arquivo(s) que já estavam sendo gravados vão terminar normalmente; "
                       "nenhum arquivo novo será iniciado.\n\n"
                       "• Fechar agora: encerra assim que esses arquivos terminarem. "
                       "As pastas incompletas podem ser continuadas depois.\n"
                       "• Aguardar terminar: continua processando e fecha sozinho no final.\n"
                       "• Continuar: volta a processar e não fecha.",
        "bt_fechar_agora": "Fechar agora",
        "bt_aguardar": "Aguardar terminar e fechar",
        "bt_continuar": "Continuar",
        "programa_fechado": "Programa fechado.",
        "rot_atualizado": "ATUALIZADO",
        "rot_ja_tinha": "JÁ TINHA",
        "rot_so_data": "SÓ DATA ARQ",
        "rot_sem_dados": "SEM DADOS",
        "rot_erro": "ERRO",
        "det_data_arquivo": "não foi possível mudar a data do arquivo",
        "det_sem_dados": "o .json não tem data nem localização",
        "det_extensao": "extensão corrigida: {de} -> {para}",
        "det_resposta_vazia": "resposta vazia do ExifTool",
        "det_exiftool_fechou": "o ExifTool fechou inesperadamente",
    },
    "en": {
        "app_titulo": "Restore Google Takeout metadata",
        "idioma": "Language:",
        "pasta_takeout": "Takeout folder:",
        "escolher": "Browse...",
        "analisar": "1. Analyze",
        "processos": "Parallel processes:",
        "processos_max": "(max {max}: this PC has {threads} threads)",
        "apagar_json": "Delete the .json files after processing each folder",
        "col_pasta": "Folder",
        "col_total": "Files",
        "col_sem_json": "No .json",
        "col_atualizado": "Updated",
        "col_ja_tinha": "Already had",
        "col_outros": "Other",
        "col_erro": "Errors",
        "col_status": "Status",
        "proc_sel": "2. Process selected",
        "proc_todas": "Process all pending",
        "parar": "Stop",
        "limpar": "Clear",
        "ver_sem_json": "Show files without .json",
        "abrir_logs": "Open logs folder",
        "progresso": "Progress",
        "pasta_atual_vazia": "Current folder: -",
        "geral_vazio": "Overall: -",
        "pasta_atual_pos": "Current folder ({pos}/{total}): {rel}",
        "pasta_atual_prog": "Current folder: {rel}  —  {feitos}/{n}",
        "geral_prog": "Overall: {feitos}/{total} files ({pct}%)",
        "geral_ritmo": "  |  {ritmo:.1f} files/s  |  ~{falta} left",
        "resumo": "{pastas} folders  |  {total} files  |  {sem} without .json  |  "
                  "{feitas} folders done",
        "pasta_principal": "(main folder)",
        "st_pendente": "Pending",
        "st_processando": "Processing...",
        "st_concluida": "Done",
        "st_concluida_erros": "Done with errors",
        "st_interrompida": "Interrupted",
        "st_antes": "earlier",
        "log_salvo_em": "Detailed log being saved to: {caminho}",
        "idioma_trocado": "Interface language: English",
        "tela_limpa": "--- Screen cleared by the user ---",
        "pasta_nao_encontrada_t": "Folder not found",
        "pasta_nao_encontrada": "The folder does not exist:\n{raiz}",
        "analisando": "Analyzing {raiz} ...",
        "resultado_analise": "--- Analysis result ---",
        "analise_pasta": "{rel}: {total} files, {sem} without .json",
        "sem_json_item": "    no .json: {nome}",
        "analise_ok": "Analysis finished in {dur:.1f} s: {pastas} folders, {total} files, "
                      "{sem} without .json.",
        "ja_concluidas": "{n} folders were already done in a previous run.",
        "aviso_sem_json": "Files without .json will not be changed. See the list in "
                          "'Show files without .json'.",
        "sem_json_titulo": "Files without .json ({n})",
        "nenhum_sem_json": "No files without .json.",
        "nenhuma_pasta_t": "No folder",
        "nenhuma_pasta": "Select one or more folders in the table.",
        "nada_analisado_t": "Nothing analyzed",
        "nada_analisado": "Click \"1. Analyze\" first.",
        "nada_fazer_t": "Nothing to do",
        "nada_fazer": "All folders are already done.",
        "exiftool_nao_t": "ExifTool not found",
        "exiftool_nao": "Put exiftool.exe in the same folder as this script or in the PATH.",
        "iniciando": "Starting: {pastas} folders, {total} files, {n} parallel processes.",
        "parando": "Stopping... files in progress will finish first.",
        "pasta_inicio": "▶ Folder {pos}/{total}: {rel} ({n} files with .json)",
        "erro_arquivo": "   ERROR {nome}: {detalhe}",
        "mais_erros": "   ...more errors in this folder; see the log file.",
        "json_apagados": "   {n} .json files deleted.",
        "resumo_pasta": "{icone} {rel}: {feitos} files in {tempo}  |  updated {atualizado}  |  "
                        "already had {ja_tinha}  |  file date only {so_data}  |  "
                        "no data {sem_dados}  |  errors {erro}",
        "sem_json_nao_alterados": "   {n} files without .json were not changed.",
        "parado_usuario": "Stopped by the user after {tempo}. You can resume later with "
                          "'Process all pending'.",
        "tudo_pronto": "All done in {tempo}.",
        "fechando": "Closing the program...",
        "erro_inesperado": "Unexpected error (details in the log file):",
        "forcar_t": "Force close",
        "forcar": "The program is waiting for processing to finish before closing.\n\n"
                  "Force it to close now? The file being written at this moment "
                  "may end up incomplete.",
        "forcado_log": "Forced close by the user.",
        "pausado_log": "⏸ Paused: files already being written will finish; "
                       "no new file will be started.",
        "encerrando_log": "Shutting down: waiting for files in progress to finish before closing. "
                          "You can resume later with 'Process all pending'.",
        "aguardando_log": "▶ Continuing. The program will close by itself when it finishes.",
        "continuando_log": "▶ Continuing processing.",
        "pausa_titulo": "Processing paused",
        "pausa_texto": "Processing has been paused.\n\n"
                       "{ativos} file(s) already being written will finish normally; "
                       "no new file will be started.\n\n"
                       "• Close now: shuts down as soon as those files finish. "
                       "Incomplete folders can be resumed later.\n"
                       "• Wait to finish: keeps processing and closes by itself at the end.\n"
                       "• Continue: resumes processing and does not close.",
        "bt_fechar_agora": "Close now",
        "bt_aguardar": "Wait to finish, then close",
        "bt_continuar": "Continue",
        "programa_fechado": "Program closed.",
        "rot_atualizado": "UPDATED",
        "rot_ja_tinha": "ALREADY HAD",
        "rot_so_data": "FILE DATE",
        "rot_sem_dados": "NO DATA",
        "rot_erro": "ERROR",
        "det_data_arquivo": "could not change the file date",
        "det_sem_dados": "the .json has no date or location",
        "det_extensao": "extension fixed: {de} -> {para}",
        "det_resposta_vazia": "empty response from ExifTool",
        "det_exiftool_fechou": "ExifTool closed unexpectedly",
    },
}


def detectar_idioma():
    """Português se o Windows (ou o sistema) estiver em português; senão inglês."""
    try:
        import ctypes
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "pt" if (langid & 0x3FF) == 0x16 else "en"  # 0x16 = LANG_PORTUGUESE
    except Exception:
        pass
    try:
        nome = (locale.getlocale()[0] or "").lower()
    except Exception:
        nome = ""
    return "pt" if nome.startswith("pt") or "portug" in nome else "en"


def carregar_config():
    try:
        with open(ARQUIVO_CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def salvar_config(**valores):
    config = carregar_config()
    config.update(valores)
    try:
        with open(ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


IDIOMA = carregar_config().get("idioma")
if IDIOMA not in TEXTOS:
    IDIOMA = detectar_idioma()


def t(chave, **valores):
    """Texto no idioma atual."""
    texto = TEXTOS[IDIOMA].get(chave) or TEXTOS["pt"][chave]
    return texto.format(**valores) if valores else texto


def nome_pasta(rel):
    return t("pasta_principal") if rel == PASTA_PRINCIPAL else rel


def texto_status(p):
    base = t("st_" + p["status"])
    return f"{base} ({p['status_info']})" if p.get("status_info") else base


# ======================================================================
#  ExifTool
# ======================================================================

def localizar_exiftool():
    for nome in ("exiftool.exe", "exiftool"):
        caminho = os.path.join(PASTA_SCRIPT, nome)
        if os.path.isfile(caminho):
            return caminho
    return shutil.which("exiftool")


class ExifTool:
    """Mantém um processo do ExifTool aberto e envia comandos para ele."""

    def __init__(self, caminho):
        self.proc = subprocess.Popen(
            [caminho, "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.contador = 0

    def executar(self, args):
        self.contador += 1
        fim = f"{{ready{self.contador}}}"
        linhas = ["-charset", "filename=utf8"] + args + [f"-execute{self.contador}"]
        self.proc.stdin.write("\n".join(linhas) + "\n")
        self.proc.stdin.flush()
        saida = []
        while True:
            linha = self.proc.stdout.readline()
            if not linha:
                raise RuntimeError(t("det_exiftool_fechou"))
            linha = linha.rstrip("\r\n")
            if linha == fim:
                return "\n".join(saida)
            saida.append(linha)

    def fechar(self):
        try:
            self.proc.stdin.write("-stay_open\nFalse\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=10)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


class PoolExifTool:
    """Alguns ExifTool abertos, compartilhados entre as threads."""

    def __init__(self, caminho, tamanho):
        self.caminho = caminho
        self.tamanho = tamanho
        self.livres = queue.Queue()
        self.todos = []
        self.trava = threading.Lock()

    def pegar(self):
        try:
            return self.livres.get_nowait()
        except queue.Empty:
            pass
        with self.trava:
            if len(self.todos) < self.tamanho:
                et = ExifTool(self.caminho)
                self.todos.append(et)
                return et
        return self.livres.get()

    def devolver(self, et):
        self.livres.put(et)

    def descartar(self, et):
        with self.trava:
            if et in self.todos:
                self.todos.remove(et)
        et.fechar()

    def fechar(self):
        with self.trava:
            for et in self.todos:
                et.fechar()
            self.todos = []


# ======================================================================
#  Ligar cada foto ao seu .json
# ======================================================================

def chave_do_json(nome_json):
    """Descobre a qual arquivo de mídia um .json se refere (em minúsculas)."""
    resto = nome_json[:-5]  # tira ".json"

    numero = None
    m = re.search(r"\((\d+)\)$", resto)
    if m:
        numero = m.group(1)
        resto = resto[: m.start()]

    # Tira ".supplemental-metadata", inclusive quando o Takeout cortou o nome (".supp", ".s"...)
    if "." in resto:
        base, ultimo = resto.rsplit(".", 1)
        if SUFIXO_SUPLEMENTAR.startswith(ultimo.lower()):
            resto = base

    # "IMG.jpg(1).json" pertence a "IMG(1).jpg"
    if numero:
        base, ext = os.path.splitext(resto)
        resto = f"{base}({numero}){ext}"

    return resto.lower()


def achar_json(nome_midia, jsons):
    nome = nome_midia.lower()
    if nome in jsons:
        return jsons[nome]

    base, ext = os.path.splitext(nome)

    # Foto editada usa o .json da original ("foto-editada.jpg" e também "foto-editada(1).jpg")
    m = re.search(r"\(\d+\)$", base)
    numero = m.group(0) if m else ""
    sem_numero = base[: m.start()] if m else base
    for sufixo in SUFIXOS_EDITADO:
        if sem_numero.endswith(sufixo):
            original = sem_numero[: -len(sufixo)]
            for candidato in (original + numero + ext, original + ext):
                if candidato in jsons:
                    return jsons[candidato]

    # Nome cortado pelo Takeout: o .json tem só o começo do nome
    melhor = None
    for chave, arquivo in jsons.items():
        if len(chave) >= 30 and nome.startswith(chave):
            if melhor is None or len(chave) > len(melhor[0]):
                melhor = (chave, arquivo)
    if melhor:
        return melhor[1]

    # Live Photo do iPhone: o vídeo .MOV usa o .json da foto com o mesmo nome
    for chave, arquivo in jsons.items():
        if os.path.splitext(chave)[0] == base:
            return arquivo

    return None


def analisar(raiz):
    """Lista as pastas que têm fotos/vídeos, com as tarefas de cada uma."""
    pastas = []
    for atual, subpastas, arquivos in os.walk(raiz):
        subpastas.sort(key=str.lower)
        jsons = {}
        midias = []
        for nome in arquivos:
            if nome.lower().endswith(".json"):
                jsons.setdefault(chave_do_json(nome), nome)
            elif os.path.splitext(nome)[1].lower() in MIDIAS:
                midias.append(nome)
        if not midias:
            continue

        tarefas, sem_json = [], []
        for nome in sorted(midias, key=str.lower):
            j = achar_json(nome, jsons)
            if j:
                tarefas.append((os.path.join(atual, nome), os.path.join(atual, j)))
            else:
                sem_json.append(os.path.join(atual, nome))

        pastas.append({
            "rel": os.path.relpath(atual, raiz),  # "." = pasta principal
            "caminho": atual,
            "total": len(midias),
            "tarefas": tarefas,
            "sem_json": sem_json,
            "cont": {k: 0 for k in CHAVES},
            "status": "pendente",
            "status_info": "",
        })
    return pastas


# ======================================================================
#  Processar um arquivo
# ======================================================================

EPOCA_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)


def data_utc(ts):
    # Conta a partir de 1970 em vez de fromtimestamp(), que falha no Windows antes de 1970
    return EPOCA_UTC + timedelta(seconds=ts)


def data_local(ts):
    """Data no horário local do PC. Antes de 1970 o Windows não sabe o fuso daquela
    época, então usa o fuso atual."""
    try:
        return datetime.fromtimestamp(ts)
    except (OSError, OverflowError, ValueError):
        return (data_utc(ts) + datetime.now().astimezone().utcoffset()).replace(tzinfo=None)


def ajustar_data_arquivo(caminho, ts):
    """Data de modificação do arquivo (o OneDrive usa quando não há data na foto)."""
    try:
        os.utime(caminho, (ts, ts))
        return True
    except (OSError, OverflowError, ValueError):
        return False


def montar_args(caminho_midia, ts, geo, descricao):
    lat = geo.get("latitude") or 0
    lon = geo.get("longitude") or 0
    alt = geo.get("altitude") or 0
    tem_gps = bool(lat or lon)  # o Takeout usa 0,0 quando não há localização
    ext = os.path.splitext(caminho_midia)[1].lower()

    if ext in FOTOS:
        # -wm cg: só preenche o que falta; foto que já tem tudo não é regravada
        args = []
        if ts:
            data = data_local(ts).strftime("%Y:%m:%d %H:%M:%S")  # horário local do PC
            args += [f"-DateTimeOriginal={data}", f"-CreateDate={data}"]
        if tem_gps:
            args += [f"-GPSLatitude*={lat}", f"-GPSLongitude*={lon}"]
            if alt:
                args += [f"-GPSAltitude*={alt}"]
        if descricao:
            args += [f"-ImageDescription={descricao}"]
        return ["-overwrite_original", "-m", "-wm", "cg"] + args if args else []

    if ext in VIDEOS:
        # Só grava se o vídeo não tiver data (ou tiver data zerada, comum no WhatsApp)
        args = []
        if ts:
            data = data_utc(ts).strftime("%Y:%m:%d %H:%M:%S")  # vídeo usa UTC
            for tag in ("CreateDate", "ModifyDate", "TrackCreateDate", "MediaCreateDate"):
                args.append(f"-QuickTime:{tag}={data}")
        if tem_gps:
            args.append(f"-Keys:GPSCoordinates={lat}, {lon}, {alt}")
        if not args:
            return []
        return ["-overwrite_original", "-m",
                "-if", "not $QuickTime:CreateDate or $QuickTime:CreateDate lt '1971'"] + args

    return []  # formatos em que o ExifTool não grava


def classificar(saida):
    for linha in saida.splitlines():
        if "Error" in linha:
            return "erro", linha.strip()
    m = re.search(r"(\d+) image files updated", saida)
    if m and int(m.group(1)) > 0:
        return "atualizado", ""
    if "unchanged" in saida or "failed condition" in saida:
        return "ja_tinha", ""
    return "erro", saida.strip() or t("det_resposta_vazia")


def executar_exiftool(pool, args):
    et = pool.pegar()
    try:
        saida = et.executar(args)
    except Exception:
        pool.descartar(et)
        raise
    pool.devolver(et)
    return saida


# "Not a valid JPEG (looks more like a RIFF)": arquivo com a extensão errada
RE_EXTENSAO_ERRADA = re.compile(r"Not a valid \w+ \(looks more like an? \w+\)")


def corrigir_extensao(caminho_midia, pool):
    """Renomeia o arquivo para a extensão do tipo real. Devolve o novo caminho ou None."""
    ext_real = executar_exiftool(pool, ["-s3", "-FileTypeExtension", caminho_midia]).strip().lower()
    if not re.fullmatch(r"[a-z0-9]{2,5}", ext_real):
        return None
    base, ext = os.path.splitext(caminho_midia)
    if ext.lower().lstrip(".") == ext_real:
        return None
    novo = f"{base}.{ext_real}"
    n = 1
    while os.path.exists(novo):  # não sobrescreve outro arquivo com o mesmo nome
        novo = f"{base}_{n}.{ext_real}"
        n += 1
    os.rename(caminho_midia, novo)
    return novo


def processar(caminho_midia, caminho_json, pool):
    with open(caminho_json, encoding="utf-8") as f:
        dados = json.load(f)

    ts = (dados.get("photoTakenTime") or {}).get("timestamp")
    ts = int(ts) if ts else None
    geo = dados.get("geoData") or {}
    descricao = " ".join((dados.get("description") or "").split())  # sem quebras de linha

    renomeado = ""
    for tentativa in range(2):
        args = montar_args(caminho_midia, ts, geo, descricao)

        if not args:
            if ts and ajustar_data_arquivo(caminho_midia, ts):
                return "so_data", renomeado
            if ts:
                return "erro", (renomeado + "  " if renomeado else "") + t("det_data_arquivo")
            return "sem_dados", t("det_sem_dados")

        saida = executar_exiftool(pool, args + [caminho_midia])
        status, detalhe = classificar(saida)

        if status == "erro" and tentativa == 0 and RE_EXTENSAO_ERRADA.search(detalhe):
            novo = corrigir_extensao(caminho_midia, pool)
            if novo:
                renomeado = t("det_extensao", de=os.path.basename(caminho_midia),
                              para=os.path.basename(novo))
                caminho_midia = novo
                continue
        break

    if ts:
        ajustar_data_arquivo(caminho_midia, ts)

    if renomeado:
        detalhe = f"{renomeado}  ({detalhe})" if detalhe else renomeado
    return status, detalhe


# ======================================================================
#  Log em arquivo e progresso salvo
# ======================================================================

class LogArquivo:
    def __init__(self):
        pasta = os.path.join(PASTA_SCRIPT, "logs")
        os.makedirs(pasta, exist_ok=True)
        self.caminho = os.path.join(pasta, f"takeout_{datetime.now():%Y-%m-%d_%H-%M-%S}.log")
        self.arquivo = open(self.caminho, "a", encoding="utf-8")
        self.trava = threading.Lock()

    def escrever(self, texto):
        with self.trava:
            if self.arquivo.closed:  # fechamento forçado com thread ainda escrevendo
                return
            self.arquivo.write(f"[{datetime.now():%H:%M:%S}] {texto}\n")
            self.arquivo.flush()

    def fechar(self):
        with self.trava:
            self.arquivo.close()


def status_salvo(registro):
    """Código do status salvo. Aceita também o formato antigo, com texto em português."""
    status = (registro or {}).get("status", "")
    if status in CONCLUIDAS:
        return status
    if status.startswith("Concluída com erros"):
        return "concluida_erros"
    if status.startswith("Concluída"):
        return "concluida"
    return None


def carregar_progresso(raiz):
    try:
        with open(ARQUIVO_PROGRESSO, encoding="utf-8") as f:
            return json.load(f).get(os.path.normcase(raiz), {})
    except (OSError, ValueError):
        return {}


def salvar_progresso(raiz, rel, status, cont):
    try:
        with open(ARQUIVO_PROGRESSO, encoding="utf-8") as f:
            tudo = json.load(f)
    except (OSError, ValueError):
        tudo = {}
    tudo.setdefault(os.path.normcase(raiz), {})[rel] = {
        "status": status, "cont": cont, "data": f"{datetime.now():%Y-%m-%d %H:%M}",
    }
    with open(ARQUIVO_PROGRESSO, "w", encoding="utf-8") as f:
        json.dump(tudo, f, ensure_ascii=False, indent=1)


def formatar_tempo(segundos):
    segundos = int(segundos)
    h, resto = divmod(segundos, 3600)
    m, s = divmod(resto, 60)
    return f"{h}h {m:02d}min" if h else f"{m}min {s:02d}s"


# ======================================================================
#  Interface
# ======================================================================

COLUNAS = ("total", "sem_json", "atualizado", "ja_tinha", "outros", "erro", "status")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("1150x760")
        self.minsize(900, 600)

        self.fila = queue.Queue()
        self.parar = threading.Event()
        self.continuar = threading.Event()  # desligado = pausado (nenhum arquivo novo começa)
        self.continuar.set()
        self.trava_ativos = threading.Lock()
        self.ativos = 0  # arquivos sendo gravados neste momento
        self.fechar_ao_terminar = False
        self.trabalhando = False
        self.pastas = []
        self.raiz_analisada = None
        self.ult_progresso = None  # últimos números de progresso, para redesenhar ao trocar idioma
        self.log_arq = LogArquivo()

        self.var_raiz = tk.StringVar(value=PASTA_PADRAO)
        self.var_proc = tk.IntVar(value=PROCESSOS_PADRAO)
        self.var_apagar = tk.BooleanVar(value=False)
        self.var_idioma = tk.StringVar(value=IDIOMAS[IDIOMA])

        self.textos = []  # (widget, chave, valores) para trocar o idioma
        self._montar_tela()
        self._aplicar_idioma()
        self._id_fila = self.after(100, self._ler_fila)
        self.protocol("WM_DELETE_WINDOW", self._fechar)
        self.log(t("log_salvo_em", caminho=self.log_arq.caminho), "info")

    # ---------------- montagem ----------------

    def _txt(self, widget, chave, **valores):
        """Registra um widget cujo texto muda junto com o idioma."""
        self.textos.append((widget, chave, valores))
        return widget

    def _montar_tela(self):
        pad = {"padx": 6, "pady": 4}

        topo = ttk.Frame(self)
        topo.pack(fill="x", **pad)
        self._txt(ttk.Label(topo), "pasta_takeout").pack(side="left")
        ttk.Entry(topo, textvariable=self.var_raiz).pack(side="left", fill="x", expand=True, padx=4)
        self._txt(ttk.Button(topo, command=self._escolher), "escolher").pack(side="left")
        self.bt_analisar = self._txt(ttk.Button(topo, command=self._analisar), "analisar")
        self.bt_analisar.pack(side="left", padx=4)
        cb_idioma = ttk.Combobox(topo, textvariable=self.var_idioma, values=list(IDIOMAS.values()),
                                 state="readonly", width=11)
        cb_idioma.pack(side="right")
        cb_idioma.bind("<<ComboboxSelected>>", self._trocar_idioma)
        self._txt(ttk.Label(topo), "idioma").pack(side="right", padx=(12, 4))

        opcoes = ttk.Frame(self)
        opcoes.pack(fill="x", **pad)
        self._txt(ttk.Label(opcoes), "processos").pack(side="left")
        ttk.Spinbox(opcoes, from_=1, to=PROCESSOS_MAX, width=4,
                    textvariable=self.var_proc).pack(side="left", padx=4)
        self._txt(ttk.Label(opcoes), "processos_max", max=PROCESSOS_MAX,
                  threads=THREADS_PC).pack(side="left")
        self._txt(ttk.Checkbutton(opcoes, variable=self.var_apagar), "apagar_json").pack(
            side="left", padx=12)
        self.lb_resumo = ttk.Label(opcoes, text="")
        self.lb_resumo.pack(side="right")

        # Tabela de pastas
        meio = ttk.Frame(self)
        meio.pack(fill="both", expand=True, **pad)
        self.tabela = ttk.Treeview(meio, columns=COLUNAS, selectmode="extended")
        self.tabela.column("#0", width=380, anchor="w")
        for c in COLUNAS:
            self.tabela.column(c, width=170 if c == "status" else 85,
                               anchor="w" if c == "status" else "e")
        barra = ttk.Scrollbar(meio, orient="vertical", command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=barra.set)
        self.tabela.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.tabela.tag_configure("ok", foreground="#1a7f37")
        self.tabela.tag_configure("erro", foreground="#cf222e")
        self.tabela.tag_configure("ativo", background="#fff4c2")

        # Botões de ação
        acoes = ttk.Frame(self)
        acoes.pack(fill="x", **pad)
        self.bt_sel = self._txt(ttk.Button(acoes, command=self._processar_sel), "proc_sel")
        self.bt_sel.pack(side="left")
        self.bt_todas = self._txt(ttk.Button(acoes, command=self._processar_todas), "proc_todas")
        self.bt_todas.pack(side="left", padx=6)
        self.bt_parar = self._txt(ttk.Button(acoes, command=self._parar, state="disabled"), "parar")
        self.bt_parar.pack(side="left")
        self.bt_limpar = self._txt(ttk.Button(acoes, command=self._limpar), "limpar")
        self.bt_limpar.pack(side="left", padx=6)
        self._txt(ttk.Button(acoes, command=self._mostrar_sem_json), "ver_sem_json").pack(side="right")
        self._txt(ttk.Button(acoes, command=lambda: self._abrir(os.path.dirname(self.log_arq.caminho))),
                  "abrir_logs").pack(side="right", padx=6)

        # Progresso
        prog = self._txt(ttk.LabelFrame(self), "progresso")
        prog.pack(fill="x", **pad)
        self.lb_pasta = ttk.Label(prog)
        self.lb_pasta.pack(anchor="w", padx=6)
        self.pb_pasta = ttk.Progressbar(prog, maximum=1)
        self.pb_pasta.pack(fill="x", padx=6, pady=2)
        self.lb_geral = ttk.Label(prog)
        self.lb_geral.pack(anchor="w", padx=6)
        self.pb_geral = ttk.Progressbar(prog, maximum=1)
        self.pb_geral.pack(fill="x", padx=6, pady=(2, 6))

        # Log na tela
        self.txt_log = ScrolledText(self, height=11, state="disabled", font=("Consolas", 9))
        self.txt_log.pack(fill="both", **pad)
        self.txt_log.tag_configure("info", foreground="#444444")
        self.txt_log.tag_configure("ok", foreground="#1a7f37")
        self.txt_log.tag_configure("aviso", foreground="#9a6700")
        self.txt_log.tag_configure("erro", foreground="#cf222e")
        self.txt_log.tag_configure("titulo", font=("Consolas", 9, "bold"))

    # ---------------- idioma ----------------

    def _aplicar_idioma(self):
        """Coloca todos os textos da tela no idioma atual."""
        self.title(t("app_titulo"))
        for widget, chave, valores in self.textos:
            widget.configure(text=t(chave, **valores))
        self.tabela.heading("#0", text=t("col_pasta"))
        for c in COLUNAS:
            self.tabela.heading(c, text=t("col_" + c))
        for i, p in enumerate(self.pastas):
            self.tabela.item(str(i), text=nome_pasta(p["rel"]))
            self._atualizar_linha(i, ativo=p["status"] == "processando")
        if self.pastas:
            self._atualizar_resumo()
        self._mostrar_progresso()

    def _trocar_idioma(self, _evento=None):
        global IDIOMA
        codigo = next(k for k, v in IDIOMAS.items() if v == self.var_idioma.get())
        if codigo == IDIOMA:
            return
        IDIOMA = codigo
        salvar_config(idioma=codigo)
        self._aplicar_idioma()
        self.log(t("idioma_trocado"), "info")

    # ---------------- utilidades ----------------

    def log(self, texto, tag="info", arquivo=True):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", f"[{datetime.now():%H:%M:%S}] {texto}\n", tag)
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")
        if arquivo:
            self.log_arq.escrever(texto)

    def _abrir(self, caminho):
        try:
            os.startfile(caminho)  # Windows
        except AttributeError:
            subprocess.Popen(["xdg-open", caminho])

    def _escolher(self):
        pasta = filedialog.askdirectory(initialdir=self.var_raiz.get() or None)
        if pasta:
            self.var_raiz.set(os.path.normpath(pasta))

    def _travar(self, ocupado):
        self.trabalhando = ocupado
        estado = "disabled" if ocupado else "normal"
        for bt in (self.bt_analisar, self.bt_sel, self.bt_todas, self.bt_limpar):
            bt.configure(state=estado)
        self.bt_parar.configure(state="normal" if ocupado else "disabled")

    def _limpar(self):
        """Limpa a tela (tabela, log e progresso). O arquivo de log e o progresso salvo ficam."""
        self.pastas = []
        self.raiz_analisada = None
        self.tabela.delete(*self.tabela.get_children())
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")
        self.pb_pasta.configure(value=0)
        self.pb_geral.configure(value=0)
        self.ult_progresso = None
        self._mostrar_progresso()
        self.lb_resumo.configure(text="")
        self.log_arq.escrever(t("tela_limpa"))

    def _mostrar_progresso(self):
        """Textos de 'Pasta atual' e 'Geral' a partir dos últimos números recebidos."""
        if not self.ult_progresso:
            self.lb_pasta.configure(text=t("pasta_atual_vazia"))
            self.lb_geral.configure(text=t("geral_vazio"))
            return
        i, feitos, n, feitos_g, total_g, ritmo, falta = self.ult_progresso
        texto = t("geral_prog", feitos=feitos_g, total=total_g, pct=feitos_g * 100 // max(1, total_g))
        if ritmo and self.trabalhando:
            texto += t("geral_ritmo", ritmo=ritmo, falta=formatar_tempo(falta))
        self.lb_geral.configure(text=texto)
        if self.trabalhando and i is not None:
            self.lb_pasta.configure(text=t("pasta_atual_prog", feitos=feitos, n=n,
                                           rel=nome_pasta(self.pastas[i]["rel"])))
        else:
            self.lb_pasta.configure(text=t("pasta_atual_vazia"))

    def _atualizar_linha(self, i, ativo=False):
        p = self.pastas[i]
        c = p["cont"]
        tags = []
        if p["status"] in CONCLUIDAS:
            tags.append("erro" if c["erro"] or p["status"] == "concluida_erros" else "ok")
        if ativo:
            tags.append("ativo")
        self.tabela.item(str(i), values=(
            p["total"], len(p["sem_json"]), c["atualizado"], c["ja_tinha"],
            c["so_data"] + c["sem_dados"], c["erro"], texto_status(p)), tags=tags)

    def _atualizar_resumo(self):
        self.lb_resumo.configure(text=t(
            "resumo", pastas=len(self.pastas),
            total=sum(p["total"] for p in self.pastas),
            sem=sum(len(p["sem_json"]) for p in self.pastas),
            feitas=sum(1 for p in self.pastas if p["status"] in CONCLUIDAS)))

    # ---------------- análise ----------------

    def _analisar(self):
        raiz = self.var_raiz.get().strip()
        if not os.path.isdir(raiz):
            messagebox.showerror(t("pasta_nao_encontrada_t"), t("pasta_nao_encontrada", raiz=raiz))
            return
        self._travar(True)
        self.bt_parar.configure(state="disabled")
        self.tabela.delete(*self.tabela.get_children())
        self.log(t("analisando", raiz=raiz), "titulo")

        def tarefa():
            try:
                inicio = time.time()
                pastas = analisar(raiz)
                self.fila.put(("analise", raiz, pastas, time.time() - inicio))
            except Exception:
                self.fila.put(("erro_fatal", traceback.format_exc()))

        threading.Thread(target=tarefa, daemon=True).start()

    def _receber_analise(self, raiz, pastas, duracao):
        self.raiz_analisada = raiz
        self.pastas = pastas
        anterior = carregar_progresso(raiz)

        for i, p in enumerate(pastas):
            salvo = anterior.get(p["rel"])
            if salvo is None and p["rel"] == PASTA_PRINCIPAL:
                salvo = anterior.get("(pasta principal)")  # nome usado em versões antigas
            status = status_salvo(salvo)
            if status:
                p["status"] = status
                p["status_info"] = salvo.get("data") or t("st_antes")
                p["cont"].update(salvo.get("cont", {}))
            self.tabela.insert("", "end", iid=str(i), text=nome_pasta(p["rel"]))
            self._atualizar_linha(i)

        self._atualizar_resumo()
        self.log_arq.escrever(t("resultado_analise"))
        for p in pastas:
            self.log_arq.escrever(t("analise_pasta", rel=nome_pasta(p["rel"]), total=p["total"],
                                    sem=len(p["sem_json"])))
            for s in p["sem_json"]:
                self.log_arq.escrever(t("sem_json_item", nome=os.path.basename(s)))

        total = sum(p["total"] for p in pastas)
        sem = sum(len(p["sem_json"]) for p in pastas)
        self.log(t("analise_ok", dur=duracao, pastas=len(pastas), total=total, sem=sem), "ok")
        ja = sum(1 for p in pastas if p["status"] in CONCLUIDAS)
        if ja:
            self.log(t("ja_concluidas", n=ja), "aviso")
        if sem:
            self.log(t("aviso_sem_json"), "aviso")
        self._travar(False)

    def _mostrar_sem_json(self):
        selecionadas = [int(i) for i in self.tabela.selection()] or range(len(self.pastas))
        linhas = []
        for i in selecionadas:
            p = self.pastas[i]
            for s in p["sem_json"]:
                nome = os.path.basename(s)
                linhas.append(nome if p["rel"] == PASTA_PRINCIPAL else f"{p['rel']}\\{nome}")
        janela = tk.Toplevel(self)
        janela.title(t("sem_json_titulo", n=len(linhas)))
        janela.geometry("700x450")
        txt = ScrolledText(janela, font=("Consolas", 9))
        txt.pack(fill="both", expand=True)
        txt.insert("end", "\n".join(linhas) if linhas else t("nenhum_sem_json"))
        txt.configure(state="disabled")

    # ---------------- processamento ----------------

    def _processar_sel(self):
        indices = sorted(int(i) for i in self.tabela.selection())
        if not indices:
            messagebox.showinfo(t("nenhuma_pasta_t"), t("nenhuma_pasta"))
            return
        self._iniciar(indices)

    def _processar_todas(self):
        if not self.pastas:
            messagebox.showinfo(t("nada_analisado_t"), t("nada_analisado"))
            return
        indices = [i for i, p in enumerate(self.pastas) if p["status"] not in CONCLUIDAS]
        if not indices:
            messagebox.showinfo(t("nada_fazer_t"), t("nada_fazer"))
            return
        self._iniciar(indices)

    def _iniciar(self, indices):
        if not self.pastas:
            return
        exiftool = localizar_exiftool()
        if not exiftool:
            messagebox.showerror(t("exiftool_nao_t"), t("exiftool_nao"))
            return
        try:
            n = max(1, min(PROCESSOS_MAX, int(self.var_proc.get())))
        except (tk.TclError, ValueError):
            n = PROCESSOS_PADRAO
        self.parar.clear()
        self.continuar.set()
        self.fechar_ao_terminar = False
        self._travar(True)
        total = sum(len(self.pastas[i]["tarefas"]) for i in indices)
        self.log(t("iniciando", pastas=len(indices), total=total, n=n), "titulo")
        threading.Thread(target=self._trabalhar,
                         args=(indices, exiftool, n, self.var_apagar.get()),
                         daemon=True).start()

    def _parar(self):
        self.parar.set()
        self.continuar.set()  # libera quem estava esperando na pausa, para encerrar
        self.bt_parar.configure(state="disabled")
        self.log(t("parando"), "aviso")

    def _tarefa(self, midia, json_, pool):
        """Um arquivo. Espera enquanto estiver pausado; arquivo já iniciado sempre termina."""
        self.continuar.wait()
        if self.parar.is_set():
            return "cancelado", ""
        with self.trava_ativos:
            self.ativos += 1
        try:
            return processar(midia, json_, pool)
        finally:
            with self.trava_ativos:
                self.ativos -= 1

    def _trabalhar(self, indices, exiftool, n, apagar_json):
        """Roda numa thread separada. Fala com a tela só pela fila."""
        enviar = self.fila.put
        pool = PoolExifTool(exiftool, n)
        total_geral = sum(len(self.pastas[i]["tarefas"]) for i in indices)
        feitos_geral = 0
        inicio_geral = time.time()
        interrompido = False

        try:
            with ThreadPoolExecutor(max_workers=n) as executor:
                for pos, i in enumerate(indices, 1):
                    if self.parar.is_set():
                        interrompido = True
                        break

                    p = self.pastas[i]
                    p["cont"] = {k: 0 for k in CHAVES}
                    p["status"], p["status_info"] = "processando", ""
                    n_tarefas = len(p["tarefas"])
                    enviar(("inicio_pasta", i, pos, len(indices)))
                    enviar(("log", t("pasta_inicio", pos=pos, total=len(indices),
                                     rel=nome_pasta(p["rel"]), n=n_tarefas), "titulo"))

                    inicio = time.time()
                    ultimo_envio = 0
                    erros_na_tela = 0
                    midias_com_erro = set()
                    cancelada = False

                    futuros = {executor.submit(self._tarefa, m, j, pool): (m, j)
                               for m, j in p["tarefas"]}
                    for futuro in as_completed(futuros):
                        if self.parar.is_set() and not cancelada:
                            cancelada = True
                            for f in futuros:
                                f.cancel()
                        if futuro.cancelled():
                            continue
                        midia, _ = futuros[futuro]
                        try:
                            status, detalhe = futuro.result()
                        except Exception as e:
                            status, detalhe = "erro", f"{type(e).__name__}: {e}"
                        if status == "cancelado":
                            continue

                        p["cont"][status] += 1
                        feitos_geral += 1
                        nome = os.path.relpath(midia, self.raiz_analisada)
                        self.log_arq.escrever(f"{t('rot_' + status):<12} {nome}"
                                              + (f"  ->  {detalhe}" if detalhe else ""))

                        if status == "erro":
                            midias_com_erro.add(midia)
                            erros_na_tela += 1
                            if erros_na_tela <= 20:
                                enviar(("log", t("erro_arquivo", nome=os.path.basename(midia),
                                                 detalhe=detalhe), "erro"))
                            elif erros_na_tela == 21:
                                enviar(("log", t("mais_erros"), "erro"))

                        agora = time.time()
                        if agora - ultimo_envio > 0.2:
                            ultimo_envio = agora
                            ritmo = feitos_geral / max(agora - inicio_geral, 0.001)
                            falta = (total_geral - feitos_geral) / max(ritmo, 0.001)
                            enviar(("progresso", i, sum(p["cont"].values()), n_tarefas,
                                    feitos_geral, total_geral, ritmo, falta))

                    feitos = sum(p["cont"].values())
                    duracao = time.time() - inicio
                    c = p["cont"]

                    if cancelada and feitos < n_tarefas:
                        p["status"], p["status_info"] = "interrompida", f"{feitos}/{n_tarefas}"
                        interrompido = True
                    else:
                        p["status"] = "concluida_erros" if c["erro"] else "concluida"
                        p["status_info"] = ""
                        salvar_progresso(self.raiz_analisada, p["rel"], p["status"], c)

                        if apagar_json:
                            # Um .json pode servir a mais de uma mídia (Live Photo, foto editada):
                            # só apaga se nenhuma delas deu erro
                            jsons_com_erro = {j for m, j in p["tarefas"] if m in midias_com_erro}
                            apagados = 0
                            for j in {j for _, j in p["tarefas"]} - jsons_com_erro:
                                try:
                                    os.remove(j)
                                    apagados += 1
                                except OSError:
                                    pass
                            enviar(("log", t("json_apagados", n=apagados), "info"))

                    enviar(("progresso", i, feitos, n_tarefas, feitos_geral, total_geral, 0, 0))
                    enviar(("fim_pasta", i))
                    resumo = t("resumo_pasta", icone="✔" if not c["erro"] else "⚠",
                               rel=nome_pasta(p["rel"]), feitos=feitos,
                               tempo=formatar_tempo(duracao), **c)
                    enviar(("log", resumo, "erro" if c["erro"] else "ok"))
                    if p["sem_json"]:
                        enviar(("log", t("sem_json_nao_alterados", n=len(p["sem_json"])), "aviso"))
        except Exception:
            enviar(("erro_fatal", traceback.format_exc()))
        finally:
            pool.fechar()
            enviar(("fim", interrompido, time.time() - inicio_geral))

    # ---------------- fila de mensagens ----------------

    def _ler_fila(self):
        try:
            while True:
                msg = self.fila.get_nowait()
                tipo = msg[0]

                if tipo == "log":
                    self.log(msg[1], msg[2])

                elif tipo == "analise":
                    self._receber_analise(*msg[1:])

                elif tipo == "inicio_pasta":
                    _, i, pos, total = msg
                    self._atualizar_linha(i, ativo=True)
                    self.tabela.see(str(i))
                    self.lb_pasta.configure(text=t("pasta_atual_pos", pos=pos, total=total,
                                                   rel=nome_pasta(self.pastas[i]["rel"])))
                    self.pb_pasta.configure(value=0, maximum=max(1, len(self.pastas[i]["tarefas"])))

                elif tipo == "progresso":
                    _, i, feitos, n, feitos_g, total_g = msg[:6]
                    self.pb_pasta.configure(value=feitos, maximum=max(1, n))
                    self.pb_geral.configure(value=feitos_g, maximum=max(1, total_g))
                    self.ult_progresso = msg[1:]
                    self._mostrar_progresso()
                    self._atualizar_linha(i, ativo=True)

                elif tipo == "fim_pasta":
                    self._atualizar_linha(msg[1])
                    self._atualizar_resumo()

                elif tipo == "fim":
                    _, interrompido, duracao = msg
                    if interrompido:
                        self.log(t("parado_usuario", tempo=formatar_tempo(duracao)), "aviso")
                    else:
                        self.log(t("tudo_pronto", tempo=formatar_tempo(duracao)), "ok")
                    self._travar(False)
                    self._mostrar_progresso()
                    if self.fechar_ao_terminar:
                        self.log(t("fechando"), "info")
                        self.after(500, self._sair)

                elif tipo == "erro_fatal":
                    self.log(t("erro_inesperado"), "erro")
                    self.log(msg[1].strip().splitlines()[-1], "erro", arquivo=False)
                    self.log_arq.escrever(msg[1])
                    self._travar(False)
        except queue.Empty:
            pass
        self._id_fila = self.after(100, self._ler_fila)

    # ---------------- fechar ----------------

    def _fechar(self):
        if not self.trabalhando:
            self._sair()
            return

        if self.fechar_ao_terminar:
            # Já mandou fechar e está esperando: última saída, caso algo trave
            if messagebox.askyesno(t("forcar_t"), t("forcar"), icon="warning"):
                self.log_arq.escrever(t("forcado_log"))
                self._sair()
            return

        self.continuar.clear()
        self.log(t("pausado_log"), "aviso")
        escolha = self._perguntar_fechar()

        if not self.trabalhando:  # terminou enquanto a pergunta estava aberta
            self.continuar.set()
            if escolha != "continuar":
                self._sair()
            return

        if escolha == "fechar":
            self.fechar_ao_terminar = True
            self.parar.set()
            self.continuar.set()
            self.bt_parar.configure(state="disabled")
            self.log(t("encerrando_log"), "aviso")
        elif escolha == "aguardar":
            self.fechar_ao_terminar = True
            self.continuar.set()
            self.log(t("aguardando_log"), "info")
        else:
            self.continuar.set()
            self.log(t("continuando_log"), "info")

    def _perguntar_fechar(self):
        """Janela com as opções. Devolve 'fechar', 'aguardar' ou 'continuar'."""
        with self.trava_ativos:
            ativos = self.ativos
        janela = tk.Toplevel(self)
        janela.title(t("pausa_titulo"))
        janela.transient(self)
        janela.resizable(False, False)
        resultado = {"valor": "continuar"}

        ttk.Label(janela, text=t("pausa_texto", ativos=ativos), wraplength=460,
                  justify="left").pack(padx=16, pady=(16, 12), anchor="w")

        def escolher(valor):
            resultado["valor"] = valor
            janela.destroy()

        botoes = ttk.Frame(janela)
        botoes.pack(padx=16, pady=(0, 16), fill="x")
        ttk.Button(botoes, text=t("bt_fechar_agora"),
                   command=lambda: escolher("fechar")).pack(side="left")
        ttk.Button(botoes, text=t("bt_aguardar"),
                   command=lambda: escolher("aguardar")).pack(side="left", padx=6)
        bt_continuar = ttk.Button(botoes, text=t("bt_continuar"),
                                  command=lambda: escolher("continuar"))
        bt_continuar.pack(side="left")
        janela.protocol("WM_DELETE_WINDOW", lambda: escolher("continuar"))
        janela.bind("<Escape>", lambda _e: escolher("continuar"))

        janela.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - janela.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - janela.winfo_height()) // 3
        janela.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        janela.grab_set()
        bt_continuar.focus_set()
        self.wait_window(janela)
        return resultado["valor"]

    def _sair(self):
        self.parar.set()
        self.continuar.set()
        try:
            self.after_cancel(self._id_fila)
        except Exception:
            pass
        self.log_arq.escrever(t("programa_fechado"))
        self.log_arq.fechar()
        self.destroy()


if __name__ == "__main__":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # deixa a janela nítida no Windows
    except Exception:
        pass
    App().mainloop()
