"""
Speak Right — versão de terminal, usando biblioteca local PT/EN.
O Google Translate/googletrans não é usado: traduções ficam em vocabulario.json.
O reconhecimento de voz online (Google Speech Recognition) requer internet.
"""
import json
import random
import os
import re
import tempfile
import unicodedata
import time

import sounddevice as sd
import scipy.io.wavfile as wav
import speech_recognition as sr

SAMPLE_RATE = 44100
DURATION = 4
MAX_ERRORS = 3
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VOCAB_PATH = os.path.join(BASE_DIR, "vocabulario.json")
LEVELS = ("fácil", "médio", "difícil")
MODES = {"1": "common", "2": "gamer"}

def normalize_answer(value):
    """Normaliza a fala: remove acentos/pontuação e artigos iniciais."""
    value = unicodedata.normalize("NFKD", str(value).lower().strip())
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = re.sub(r"[^a-z0-9 ]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    # Retira artigos iniciais de forma repetida para tolerar pequenas variações.
    while True:
        stripped = re.sub(r"^(a|an|the)\s+", "", value).strip()
        if stripped == value:
            break
        value = stripped
    return value

def load_vocabulary():
    """Carrega e valida biblioteca PT->EN."""
    with open(VOCAB_PATH, encoding="utf-8") as file:
        vocab = json.load(file)
    for mode in ("common", "gamer"):
        if mode not in vocab:
            raise ValueError(f"Modo ausente na biblioteca: {mode}")
        for level in LEVELS:
            items = vocab[mode].get(level)
            if not isinstance(items, list) or not items:
                raise ValueError(f"Lista vazia ou inválida: {mode}/{level}")
            for i, item in enumerate(items):
                if not isinstance(item, dict) or not item.get("pt") or not item.get("en") or not item.get("emoji") or not isinstance(item.get("accepted", []), list):
                    raise ValueError(f"Entrada inválida em {mode}/{level}, item {i+1}")
    return vocab

def choose_mode():
    print("\nEscolha o modo:")
    print("1 - Palavras comuns")
    print("2 - Gamer (Minecraft, Terraria e Roblox)")
    selected = input(">>> ").strip()
    while selected not in MODES:
        print("Opção inválida. Digite 1 ou 2.")
        selected = input(">>> ").strip()
    return MODES[selected]

def choose_level():
    print("\nEscolha a dificuldade: fácil / médio / difícil")
    level = input(">>> ").strip().lower()
    while level not in LEVELS:
        print("Dificuldade inválida. Escolha fácil, médio ou difícil.")
        level = input(">>> ").strip().lower()
    return level

def capture_and_recognize(recognizer):
    """Grava voz temporariamente e retorna a frase reconhecida."""
    temp_path = None
    try:
        print(f"Gravando {DURATION} segundos. Fale a tradução em inglês...")
        recording = sd.rec(int(DURATION * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                          channels=1, dtype="int16")
        sd.wait()
        if recording is None or recording.size == 0 or not recording.any():
            raise RuntimeError("Nenhum áudio foi capturado. Verifique o microfone.")
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
            temp_path = temp.name
        wav.write(temp_path, SAMPLE_RATE, recording)
        with sr.AudioFile(temp_path) as source:
            audio = recognizer.record(source)
        return recognizer.recognize_google(audio, language="en-US")
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass

def main():
    print("Bem-vindo ao Speak Right!")
    print("Você verá uma palavra em português e falará a tradução em inglês.")
    try:
        vocabulary = load_vocabulary()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Erro ao carregar vocabulario.json: {exc}")
        return

    mode = choose_mode()
    level = choose_level()
    questions = list(vocabulary[mode][level])
    random.shuffle(questions)
    mode_name = "Palavras comuns" if mode == "common" else "Gamer"
    print(f"\nModo: {mode_name} | dificuldade: {level.capitalize()}")
    if mode == "gamer":
        print("Vocabulário de Minecraft, Terraria e Roblox")
    print("Regras: +1 ponto por acerto; 1 erro por resposta errada/não entendida; 3 erros encerram.")
    time.sleep(1)

    recognizer = sr.Recognizer()
    score = errors = 0
    for number, item in enumerate(questions, start=1):
        if errors >= MAX_ERRORS:
            break
        print(f"\nPergunta {number}/{len(questions)}")
        print(f"Palavra: {item.get('emoji', '🔤')}  {item['pt']}")
        try:
            spoken = capture_and_recognize(recognizer)
            normalized_spoken = normalize_answer(spoken)
            answers = item.get("accepted", [])
            if not isinstance(answers, list):
                answers = []
            valid_answers = {normalize_answer(item["en"])}
            valid_answers.update(normalize_answer(answer) for answer in answers if answer)
            print(f"Você disse: {spoken}")
            if normalized_spoken in valid_answers:
                score += 1
                print("Correto! +1 ponto")
            else:
                errors += 1
                print(f"Resposta incorreta. Resposta esperada: {item['en']} | Erros: {errors}/{MAX_ERRORS}")
        except sr.UnknownValueError:
            errors += 1
            print(f"Não consegui entender a fala. Erros: {errors}/{MAX_ERRORS}")
        except sr.RequestError as exc:
            print(f"Reconhecimento de voz indisponível (internet/serviço): {exc}")
            print("Esta pergunta não será contabilizada como erro. Encerrando partida.")
            break
        except (sd.PortAudioError, OSError) as exc:
            print(f"Problema de microfone/gravação: {exc}")
            print("A tentativa não foi contabilizada. Encerrando partida.")
            break
        except Exception as exc:
            print(f"Erro inesperado na gravação ou reconhecimento: {exc}")
            print("A tentativa não foi contabilizada. Encerrando partida.")
            break
        if errors >= MAX_ERRORS:
            print("\nGame over! Você atingiu 3 erros.")
            break

    print("\n================================")
    print("FIM DE JOGO!")
    print(f"Modo: {mode_name} | Nível: {level.capitalize()}")
    print(f"Pontuação final: {score}")
    print(f"Total de erros: {errors}/{MAX_ERRORS}")
    print("================================")

if __name__ == "__main__":
    main()
