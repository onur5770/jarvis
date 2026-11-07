"""WhatsApp mesajı ve kişi rehberi.

"Ahmet'e WhatsApp'tan yarın geliyorum yaz" → tarayıcıda WhatsApp Web, Ahmet'in sohbeti, mesaj HAZIR yazılmış
olarak açılır. Göndermek için kullanıcı Enter'a basar (Jarvis kendi başına mesaj GÖNDERMEZ: Wayland'de
klavye taklidi ek kurulum ister, ayrıca yanlış kişiye gitmesin diye son adım kullanıcıda).

Rehber: data/kisiler.yaml (git'e girmez). Elle düzenlenebilir ya da sesle eklenir:
"Ahmet'in numarası 0532 123 45 67, kaydet".
"""

import difflib
import re
import urllib.parse

import yaml

from . import STR, ToolResult, tool


def _file(ctx):
    return ctx.data_dir / "kisiler.yaml"


def load_contacts(ctx) -> dict[str, str]:
    f = _file(ctx)
    if not f.exists():
        return {}
    try:
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        return {str(k): str(v) for k, v in data.items()}
    except yaml.YAMLError:
        return {}


def normalize_phone(raw: str) -> str | None:
    """'0532 123 45 67' / '+90 532 123 4567' / '5321234567' → '905321234567' (uluslararası, sadece rakam)."""
    d = re.sub(r"\D", "", raw)
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 11 and d.startswith("0"):
        d = "90" + d[1:]
    elif len(d) == 10 and d.startswith("5"):
        d = "90" + d
    return d if 10 <= len(d) <= 15 else None


def _norm(s: str) -> str:
    s = s.replace("İ", "i").replace("I", "ı").lower().strip()
    return re.sub(r"['’]\w*$", "", s).strip()          # "Ahmet'e" → "ahmet"


def find_contact(name: str, contacts: dict[str, str]) -> tuple[str, str] | None:
    want = _norm(name)
    keys = {_norm(k): k for k in contacts}
    if want in keys:
        k = keys[want]
        return k, contacts[k]
    starts = [k for nk, k in keys.items() if nk.startswith(want) or want.startswith(nk)]
    if len(starts) == 1:
        return starts[0], contacts[starts[0]]
    m = difflib.get_close_matches(want, list(keys), n=1, cutoff=0.8)
    if m:
        k = keys[m[0]]
        return k, contacts[k]
    return None


def _dative(name: str) -> str:
    """'Ahmet' → "Ahmet'e", 'Ayşe' → "Ayşe'ye", 'Onur' → "Onur'a" (yönelme eki)."""
    low = name.replace("İ", "i").replace("I", "ı").lower()
    vowels = [c for c in low if c in "aıoueiöü"]
    v = "a" if (vowels and vowels[-1] in "aıou") else "e"
    return f"{name}'y{v}" if low and low[-1] in "aıoueiöü" else f"{name}'{v}"


@tool("whatsapp_message",
      "WhatsApp'tan bir kişiye mesaj yazar (WhatsApp Web'de mesajı hazır açar). 'X'e WhatsApp'tan şunu yaz/gönder' "
      "isteklerinde bunu kullan; web_search değil. person: sadece kişinin adı, message: sadece mesajın kendisi.",
      {"person": STR | {"description": "Kişinin adı, ek olmadan (ör. 'Ahmet')"},
       "message": STR | {"description": "Gönderilecek mesaj, kullanıcının söylediği gibi"}},
      ["person", "message"],
      confirm_text=lambda c, a: f"{_dative(a.get('person', ''))} WhatsApp'tan '{a.get('message', '')}' yazayım mı efendim?")
def whatsapp_message(ctx, person: str, message: str):
    person, message = person.strip(), message.strip()
    if not message:
        return ToolResult(f"{_dative(person)} ne yazayım efendim?", ok=False)
    hit = find_contact(person, load_contacts(ctx))
    if not hit:
        return ToolResult(f"{person} adlı birinin numarasını bilmiyorum efendim, numarasını söylerseniz rehbere "
                          f"kaydederim.", ok=False)
    name, phone = hit
    num = normalize_phone(phone)
    if not num:
        return ToolResult(f"{name} için kayıtlı numara hatalı görünüyor efendim.", ok=False)
    url = f"https://web.whatsapp.com/send?phone={num}&text={urllib.parse.quote(message)}"
    ctx.run(["xdg-open", url], detach=True)
    return ToolResult(f"{_dative(name)} mesajı WhatsApp'ta hazırladım efendim, göndermek için Enter'a basmanız yeterli.",
                      data={"url": url})


@tool("save_contact", "Rehbere kişi ekler ya da numarasını günceller ('Ahmet'in numarası 0532..., kaydet').",
      {"name": STR, "phone": STR}, ["name", "phone"],
      confirm_text=lambda c, a: f"{a.get('name', '')} için {a.get('phone', '')} numarasını kaydedeyim mi efendim?")
def save_contact(ctx, name: str, phone: str):
    name = re.sub(r"['’]\w*$", "", name.strip()).strip()
    num = normalize_phone(phone)
    if not name or not num:
        return ToolResult("Numarayı tam anlayamadım efendim, tekrar söyler misiniz?", ok=False)
    contacts = load_contacts(ctx)
    old = find_contact(name, contacts)
    key = old[0] if old else name
    contacts[key] = "+" + num
    if not ctx.dry_run:
        f = _file(ctx)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("# Jarvis rehberi: ad: numara  (git'e girmez)\n" +
                     yaml.safe_dump(contacts, allow_unicode=True, sort_keys=True), encoding="utf-8")
        f.chmod(0o600)
    return ToolResult(f"{key} rehbere {'güncellendi' if old else 'eklendi'} efendim.")
