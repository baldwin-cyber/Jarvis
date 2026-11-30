#!/usr/bin/env python3
"""
JARVIS - Yerel LLM sohbet istemcisi.
llama.cpp'nin OpenAI-uyumlu /v1/chat/completions ucunu kullanir.
Gereksinim: ek pip yok, sadece Python 3 standart kutuphanesi.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8080/v1/chat/completions"


def stream_request(url, payload, timeout):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            try:
                obj = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            delta = obj.get("choices", [{}])[0].get("delta", {})
            piece = delta.get("content")
            if piece:
                sys.stdout.write(piece)
                sys.stdout.flush()


def single_request(url, payload, timeout):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        obj = json.loads(resp.read().decode("utf-8"))
    return obj["choices"][0]["message"]["content"]


def main():
    ap = argparse.ArgumentParser(description="Jarvis yerel sohbet istemcisi")
    ap.add_argument("-u", "--url", default=DEFAULT_URL, help="API adresi")
    ap.add_argument("-m", "--model", default="local", help="model adi")
    ap.add_argument("-s", "--system", default="", help="sistem istemi")
    ap.add_argument("-t", "--temperature", type=float, default=0.7)
    ap.add_argument("-n", "--max-tokens", type=int, default=512)
    ap.add_argument("--no-stream", action="store_true")
    ap.add_argument("-p", "--prompt", default="", help="tek seferlik soru (interaktif degil)")
    args = ap.parse_args()

    messages = []
    if args.system:
        messages.append({"role": "system", "content": args.system})
    payload = {
        "model": args.model,
        "messages": messages,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "stream": not args.no_stream,
    }

    if args.prompt:
        payload["messages"].append({"role": "user", "content": args.prompt})
        try:
            if args.no_stream:
                print(single_request(args.url, payload, 600))
            else:
                stream_request(args.url, payload, 600)
                print()
        except urllib.error.URLError as exc:
            print("[HATA] Sunucuya ulasilamadi: %s" % exc, file=sys.stderr)
            print("Once scripts/start-server.cmd calistir.", file=sys.stderr)
            return 1
        return 0

    print("Jarvis hazir. Cikis icin 'q' yaz.\n")
    while True:
        try:
            user = input("Sen > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if user.lower() in ("q", "quit", "cikis", "exit"):
            return 0
        if not user:
            continue
        payload["messages"].append({"role": "user", "content": user})
        print("Jarvis > ", end="", flush=True)
        try:
            if args.no_stream:
                print(single_request(args.url, payload, 600))
            else:
                stream_request(args.url, payload, 600)
                print()
        except urllib.error.HTTPError as exc:
            print("\n[HTTP %s] %s" % (exc.code, exc.read().decode("utf-8", "ignore")[:400]))
        except Exception as exc:
            print("\n[HATA] %s" % exc)


if __name__ == "__main__":
    sys.exit(main())
