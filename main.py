import os, re, json, threading, xml.etree.ElementTree as ET
import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.spinner import Spinner

UA = {"User-Agent": "Mozilla/5.0"}
BASE = 76561197960265728


def resolve(text):
    t = text.strip()
    if not t:
        return None
    m = re.search(r"partner=(\d+)", t)
    if m:
        return str(int(m.group(1)) + BASE)
    m = re.search(r"(7656119\d{10})", t)
    if m:
        return m.group(1)
    m = re.search(r"steamcommunity\.com/id/([^/?\s]+)", t)
    vanity = m.group(1) if m else (t if re.fullmatch(r"[\w\-]{2,32}", t) else None)
    if vanity:
        r = requests.get(f"https://steamcommunity.com/id/{vanity}/?xml=1",
                         headers=UA, timeout=20)
        sid = ET.fromstring(r.content).findtext("steamID64")
        return sid
    return None


def get_prices(currency, kind):
    r = requests.get("https://api.skinport.com/v1/items",
                     params={"app_id": 730, "currency": currency},
                     headers={"Accept-Encoding": "br", **UA}, timeout=60)
    r.raise_for_status()
    out = {}
    for i in r.json():
        v = i.get(kind) or i.get("min_price") or i.get("suggested_price")
        if v:
            out[i["market_hash_name"]] = float(v)
    return out


def get_inventory(steamid):
    r = requests.get(f"https://steamcommunity.com/inventory/{steamid}/730/2",
                     params={"l": "english", "count": 2000},
                     headers=UA, timeout=30)
    if r.status_code == 403:
        raise Exception("private inventory")
    if r.status_code == 429:
        raise Exception("rate limited, try later")
    r.raise_for_status()
    d = r.json()
    if not d or not d.get("assets"):
        raise Exception("empty or private")
    desc = {(x["classid"], x["instanceid"]): x for x in d["descriptions"]}
    items = {}
    for a in d["assets"]:
        x = desc.get((a["classid"], a["instanceid"]))
        if x and x.get("marketable"):
            n = x["market_hash_name"]
            items[n] = items.get(n, 0) + int(a.get("amount", 1))
    return items


class Root(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", padding=8, spacing=6, **kw)
        self.app = app
        self.entry = TextInput(hint_text="Profile link, SteamID64 or trade link",
                               multiline=False, size_hint_y=None, height=48)
        self.entry.bind(on_text_validate=lambda *_: self.add())
        row = BoxLayout(size_hint_y=None, height=48, spacing=6)
        row.add_widget(Button(text="Paste", on_release=self.paste))
        row.add_widget(Button(text="+ Add", on_release=lambda *_: self.add()))
        self.cur = Spinner(text=app.cfg.get("currency", "USD"),
                           values=("USD", "EUR", "GBP", "CAD", "AUD", "RUB", "TRY"))
        self.kind = Spinner(text=app.cfg.get("kind", "min_price"),
                            values=("min_price", "suggested_price", "median_price", "mean_price"))
        row2 = BoxLayout(size_hint_y=None, height=48, spacing=6)
        row2.add_widget(self.cur)
        row2.add_widget(self.kind)
        self.accl = GridLayout(cols=1, size_hint_y=None, spacing=2)
        self.accl.bind(minimum_height=self.accl.setter("height"))
        sv = ScrollView(size_hint_y=0.35)
        sv.add_widget(self.accl)
        self.calc = Button(text="Calculate", size_hint_y=None, height=56,
                           on_release=self.calculate)
        self.out = Label(text="", size_hint_y=None, halign="left", valign="top",
                         markup=True)
        self.out.bind(width=lambda *_: setattr(self.out, "text_size", (self.out.width, None)),
                      texture_size=lambda *_: setattr(self.out, "height", self.out.texture_size[1]))
        sv2 = ScrollView()
        sv2.add_widget(self.out)
        for w in (self.entry, row, row2, sv, self.calc, sv2):
            self.add_widget(w)
        self.refresh()

    def paste(self, *_):
        from kivy.core.clipboard import Clipboard
        self.entry.text = Clipboard.paste() or ""

    def add(self):
        t = self.entry.text.strip()
        if t:
            self.app.accounts.append(t)
            self.app.save()
            self.entry.text = ""
            self.refresh()

    def remove(self, t):
        self.app.accounts.remove(t)
        self.app.save()
        self.refresh()

    def refresh(self):
        self.accl.clear_widgets()
        for t in self.app.accounts:
            r = BoxLayout(size_hint_y=None, height=40)
            r.add_widget(Label(text=t[-40:], halign="left"))
            r.add_widget(Button(text="X", size_hint_x=None, width=48,
                                on_release=lambda _b, t=t: self.remove(t)))
            self.accl.add_widget(r)

    def calculate(self, *_):
        self.app.cfg.update(currency=self.cur.text, kind=self.kind.text)
        self.app.save()
        self.calc.disabled = True
        self.out.text = "Loading prices..."
        threading.Thread(target=self.work, daemon=True).start()

    def set_out(self, s):
        Clock.schedule_once(lambda dt: setattr(self.out, "text", s))

    def work(self):
        try:
            prices = get_prices(self.cur.text, self.kind.text)
        except Exception as e:
            self.set_out(f"Skinport error: {e}")
            Clock.schedule_once(lambda dt: setattr(self.calc, "disabled", False))
            return
        lines, total = [], 0.0
        for a in list(self.app.accounts):
            try:
                sid = resolve(a)
                if not sid:
                    raise Exception("cannot read ID")
                inv = get_inventory(sid)
                val = sum(prices.get(n, 0) * c for n, c in inv.items())
                total += val
                lines.append(f"{sid}: {sum(inv.values())} items = {val:,.2f} {self.cur.text}")
            except Exception as e:
                lines.append(f"{a[-30:]}: ERROR {e}")
            self.set_out("\n".join(lines))
        lines.append(f"\n[b]TOTAL: {total:,.2f} {self.cur.text}[/b]")
        self.set_out("\n".join(lines))
        Clock.schedule_once(lambda dt: setattr(self.calc, "disabled", False))


class SteamApp(App):
    def build(self):
        self.title = "Steam Skin Value"
        self.path = os.path.join(self.user_data_dir, "data.json")
        self.accounts, self.cfg = [], {}
        if os.path.exists(self.path):
            d = json.load(open(self.path))
            self.accounts, self.cfg = d.get("accounts", []), d.get("cfg", {})
        return Root(self)

    def save(self):
        json.dump({"accounts": self.accounts, "cfg": self.cfg}, open(self.path, "w"))


SteamApp().run()
