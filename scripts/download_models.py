"""Download the models used by the studio.

    python scripts/download_models.py                 # the light model + voices
    python scripts/download_models.py --model qwen3-14b
    python scripts/download_models.py --sample        # only Qwen4 35B-A3B

Models are stored in the Fable data folder, not in this repository:

    ~/Library/Application Support/Fable/models

The studio itself can also download everything from its model panel.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import model_hub  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Download the Fable models")
    parser.add_argument(
        "--model", default=None,
        help="qwen4-35b, qwen3-14b, qwen3-8b, or a Hugging Face repo id (default: use what is already here, else qwen3-8b)",
    )
    parser.add_argument("--no-model", action="store_true", help="skip the AI model")
    parser.add_argument("--no-voices", action="store_true", help="skip the Kokoro voices")
    args = parser.parse_args()

    if not args.no_model:
        escolhido = args.model
        if not escolhido:
            atual = model_hub.estado_atual()
            if atual["pronto"]:
                print(f"Using {atual['nome']} at {atual['caminho']}")
            else:
                escolhido = model_hub.PADRAO
        if escolhido and not model_hub._entrada(escolhido):
            # A repo id is accepted too; remember it for the studio.
            model_hub.selecionar(escolhido)
            print(f"Using {escolhido} (downloaded by the studio on first run)")
            escolhido = None
        if escolhido:
            entrada = model_hub._entrada(escolhido)
            if model_hub._resolver_instalado(entrada):
                print(f"{entrada['nome']} is already here.")
            else:
                print(f"Downloading {entrada['nome']} ({entrada['tamanho']})…")
                model_hub.baixar_modelo(escolhido, esperar=True)
                entrada = model_hub._entrada(escolhido)
                if not model_hub._resolver_instalado(entrada):
                    raise SystemExit("The model did not finish downloading.")

    if not args.no_voices:
        if model_hub.kokoro_pronto():
            print("The voices are already here.")
        else:
            print("Downloading the Kokoro voices (340 MB)…")
            model_hub.baixar_vozes()
            while model_hub.progresso()["ativo"]:
                estado = model_hub.progresso()
                print(f"\r  {estado['pct']:.0f}%", end="", flush=True)
                import time
                time.sleep(0.5)
            if not model_hub.kokoro_pronto():
                raise SystemExit("The voices did not finish downloading.")
            print("\r  100%")

    print(f"Everything is ready in {model_hub.paths.MODELS_DIR}")


if __name__ == "__main__":
    main()
