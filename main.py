import os, re, json, threading, xml.etree.ElementTree as ET
import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import ListProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import AsyncImage
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

UA = {"User-Agent": "Mozilla/5.0"}
BASE = 76561197960265728
IMG = "https://community.cloudflare.steamstatic.com/economy/image/"
SYM = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "C$", "AUD": "A$", "RUB": "₽", "TRY": "₺"}
GRAY = "8a94ab"

Window.clearcolor = (0.04, 0.05, 0.08, 1)
Window.softinput_mode = "below_target"

KV = """
<Txt>:
    size_hint_y: None
    text_size: self.width, None
    height: self.texture_size[1] + dp(2)
    halign: 'left'
    markup: True
    color: 0.92, 0.94, 0.98, 1

<Cell>:
    markup: True
    text_size: self.size
    valign: 'middle'
    halign: 'left'
    shorten: True
    shorten_from: 'right'
    color: 0.92, 0.94, 0.98, 1

<Card>:
    orientation: 'vertical'
    size_hint_y: None
    height: self.minimum_height + dp(28)
    padding: dp(14)
    spacing: dp(10)
    canvas.before:
        Color:
            rgba: self.bg
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]

<Hero>:
    canvas.before:
        Color:
            rgba: 1, 1, 1, 0.07
        Ellipse:
            pos: self.right - dp(120), self.y + dp(8)
            size: dp(104), dp(104)
        Color:
            rgba: 1, 1, 1, 0.05
        Ellipse:
            pos: self.right - dp(70), self.y + dp(50)
            size: dp(60), dp(60)

<AppBar>:
    size_hint_y: None
    height: dp(60)
    padding: dp(16), dp(8)
    canvas.before:
        Color:
            rgba: 0.07, 0.09, 0.13, 1
        Rectangle:
            pos: self.pos
            size: self.size
        Color:
            rgba: 0.25, 0.55, 1, 1
        Rectangle:
            pos: self.x, self.y
            size: self.width, dp(2)

<RoundBtn>:
    background_normal: ''
    background_down: ''
    background_color: 0, 0, 0, 0
    bold: True
    font_size: sp(16)
    color: 1, 1, 1, 1
    canvas.before:
        Color:
            rgba: self.bg if self.state == 'normal' else (0.3, 0.35, 0.5, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
"""


class Txt(Label):
    pass


class Cell(Label):
    pass


class Card(BoxLayout):
    bg = ListProperty([0.09, 0.11, 0.16, 1])


class Hero(Card):
    pass


class AppBar(BoxLayout):
    pass


class RoundBtn(Button):
    bg = ListProperty([0.22, 0.45, 0.95, 1])


def sec(text):
    return Txt(text=f"[size=12sp][b][color={GRAY}]{text.upper()}[/color][/b][/size]")


def inp(**kw):
    return TextInput(background_normal="", background_active="",
                     background_color=(0.14, 0.16, 0.23, 1),
                     foreground_color=(1, 1, 1, 1), hint_text_color=(0.5, 0.55, 0.65, 1),
                     cursor_color=(0.4, 0.65, 1, 1), padding=[dp(12), dp(15)],
                     multiline=False, size_hint_y=None, height=dp(52), **kw)


def spin(text, values):
    return Spinner(text=text, values=values, background_normal="",
                   background_color=(0.14, 0.16, 0.23, 1), color=(1, 1, 1, 1),
                   size_hint_y=None, height=dp(48))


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
        return ET.fromstring(r.content).findtext("steamID64")
    return None


def profile(sid):
    try:
        r = requests.get(f"https://steamcommunity.com/profiles/{sid}/?xml=1",
                         headers=UA, timeout=20)
        x = ET.fromstring(r.content)
        return x.findtext("steamID") or sid, x.findtext("avatarFull") or ""
    except Exception:
        return sid, ""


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
                     params={"l": "english", "count": 2000}, headers=UA, timeout=30)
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
            if n not in items:
                items[n] = [0, x.get("icon_url", ""), x.get("name_color") or "d2d2d2"]
            items[n][0] += int(a.get("amount", 1))
    return items


class SteamApp(App):
    def build(self):
        self.title = "Skin Value"
        self.path = os.path.join(self.user_data_dir, "data.json")
        self.accounts, self.cfg = [], {}
        if os.path.exists(self.path):
            try:
                d = json.load(open(self.path))
                self.accounts, self.cfg = d.get("accounts", []), d.get("cfg", {})
            except Exception:
                pass
        Builder.load_string(KV)

        root = BoxLayout(orientation="vertical")
        bar = AppBar()
        bar.add_widget(Cell(text="[size=21sp][b]SKIN[color=4d8dff]VALUE[/color][/b][/size]"))
        bar.add_widget(Cell(text=f"[size=12sp][color={GRAY}]CS2  ·  Skinport[/color][/size]",
                            halign="right", size_hint_x=None, width=dp(120)))
        root.add_widget(bar)

        self.sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.box = BoxLayout(orientation="vertical", size_hint_y=None,
                             padding=dp(14), spacing=dp(14))
        self.box.bind(minimum_height=self.box.setter("height"))
        self.sv.add_widget(self.box)
        root.add_widget(self.sv)

        # hero
        self.hero = Hero(bg=[0.12, 0.33, 0.85, 1])
        self.hero.add_widget(Txt(text="[size=12sp][b][color=cfe0ff]TOTAL INVENTORY VALUE[/color][/b][/size]"))
        self.hero_val = Txt(text="[size=38sp][b]0.00[/b][/size]")
        self.hero.add_widget(self.hero_val)
        self.hero_sub = Txt(text="[color=cfe0ff]0 accounts  ·  0 items[/color]")
        self.hero.add_widget(self.hero_sub)
        self.box.add_widget(self.hero)

        # add
        c = Card()
        c.add_widget(sec("Add account"))
        self.entry = inp(hint_text="Profile link, SteamID64 or trade link")
        self.entry.bind(on_text_validate=lambda *_: self.add())
        c.add_widget(self.entry)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        row.add_widget(RoundBtn(text="Paste", bg=[0.2, 0.23, 0.32, 1], on_release=self.paste))
        row.add_widget(RoundBtn(text="+ Add", on_release=lambda *_: self.add()))
        c.add_widget(row)
        self.box.add_widget(c)

        # accounts
        self.acc_card = Card()
        self.box.add_widget(self.acc_card)

        # options
        o = Card()
        o.add_widget(sec("Options"))
        r2 = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        self.cur = spin(self.cfg.get("currency", "USD"), tuple(SYM.keys()))
        self.kind = spin(self.cfg.get("kind", "min_price"),
                         ("min_price", "suggested_price", "median_price", "mean_price"))
        r2.add_widget(self.cur)
        r2.add_widget(self.kind)
        o.add_widget(r2)
        self.box.add_widget(o)

        self.calc = RoundBtn(text="CALCULATE VALUE", size_hint_y=None, height=dp(58),
                             bg=[0.13, 0.7, 0.45, 1], on_release=self.calculate)
        self.box.add_widget(self.calc)
        self.status = Txt(text="", color=(0.55, 0.6, 0.72, 1))
        self.box.add_widget(self.status)

        self.res = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(14))
        self.res.bind(minimum_height=self.res.setter("height"))
        self.box.add_widget(self.res)

        self.refresh()
        return root

    def save(self):
        json.dump({"accounts": self.accounts, "cfg": self.cfg}, open(self.path, "w"))

    def paste(self, *_):
        from kivy.core.clipboard import Clipboard
        self.entry.text = Clipboard.paste() or ""

    def add(self):
        t = self.entry.text.strip()
        if t:
            self.accounts.append(t)
            self.save()
            self.entry.text = ""
            self.refresh()

    def remove(self, t):
        self.accounts.remove(t)
        self.save()
        self.refresh()

    def refresh(self):
        self.acc_card.clear_widgets()
        self.acc_card.add_widget(sec(f"Accounts ({len(self.accounts)})"))
        if not self.accounts:
            self.acc_card.add_widget(Txt(text=f"[color={GRAY}]No accounts yet. Add one above.[/color]"))
        for t in self.accounts:
            r = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
            short = t if len(t) <= 40 else "…" + t[-39:]
            r.add_widget(Cell(text=short))
            r.add_widget(RoundBtn(text="X", size_hint_x=None, width=dp(44),
                                  bg=[0.7, 0.22, 0.28, 1],
                                  on_release=lambda _b, t=t: self.remove(t)))
            self.acc_card.add_widget(r)

    # ---------- calculation ----------
    def calculate(self, *_):
        if not self.accounts:
            self.status.text = "Add at least one account first."
            return
        self.cfg.update(currency=self.cur.text, kind=self.kind.text)
        self.save()
        self.calc.disabled = True
        self.calc.opacity = 0.5
        self.res.clear_widgets()
        self.run_total, self.run_items, self.run_acc = 0.0, 0, 0
        self.update_hero(SYM.get(self.cur.text, ""))
        self.status.text = "Loading Skinport prices..."
        self.sv.scroll_y = 1
        threading.Thread(target=self.work, daemon=True).start()

    def ui(self, fn):
        Clock.schedule_once(lambda dt: fn())

    def update_hero(self, sym):
        self.hero_val.text = f"[size=38sp][b]{sym}{self.run_total:,.2f}[/b][/size]"
        self.hero_sub.text = (f"[color=cfe0ff]{self.run_acc} accounts  ·  "
                              f"{self.run_items} items[/color]")

    def work(self):
        cur = self.cur.text
        sym = SYM.get(cur, "")
        try:
            prices = get_prices(cur, self.kind.text)
        except Exception as e:
            self.ui(lambda: self.finish(f"Skinport error: {e}"))
            return
        n = len(self.accounts)
        for idx, a in enumerate(list(self.accounts), 1):
            self.ui(lambda idx=idx: setattr(self.status, "text",
                                            f"Checking account {idx} of {n}..."))
            try:
                sid = resolve(a)
                if not sid:
                    raise Exception("cannot read ID")
                inv = get_inventory(sid)
                name, avatar = profile(sid)
                rows = sorted(((prices.get(k, 0) * v[0], k, v[0], v[1], v[2])
                               for k, v in inv.items()), reverse=True)
                val = sum(r[0] for r in rows)
                cnt = sum(v[0] for v in inv.values())
                self.ui(lambda: self.add_result(sid, name, avatar, cnt, val, rows[:5], sym))
            except Exception as e:
                self.ui(lambda a=a, e=e: self.add_error(a, str(e)))
        self.ui(lambda: self.finish("Done."))

    def add_result(self, sid, name, avatar, cnt, val, top, sym):
        self.run_total += val
        self.run_items += cnt
        self.run_acc += 1
        self.update_hero(sym)

        c = Card()
        head = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(12))
        head.add_widget(AsyncImage(source=avatar, size_hint=(None, None),
                                   size=(dp(58), dp(58)), fit_mode="contain"))
        info = BoxLayout(orientation="vertical")
        info.add_widget(Cell(text=f"[size=17sp][b]{name}[/b][/size]"))
        info.add_widget(Cell(text=f"[size=12sp][color={GRAY}]{cnt} items  ·  {sid}[/color][/size]"))
        head.add_widget(info)
        head.add_widget(Cell(text=f"[size=20sp][b][color=4ade80]{sym}{val:,.2f}[/color][/b][/size]",
                             halign="right", size_hint_x=None, width=dp(120)))
        c.add_widget(head)
        if top:
            c.add_widget(sec("Most valuable"))
        for v, k, count, icon, col in top:
            if v <= 0:
                continue
            row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
            row.add_widget(AsyncImage(source=f"{IMG}{icon}/96fx96f" if icon else "",
                                      size_hint=(None, None), size=(dp(48), dp(48)),
                                      fit_mode="contain"))
            row.add_widget(Cell(text=f"[color={col}]{count}x {k}[/color]"))
            row.add_widget(Cell(text=f"[b]{sym}{v:,.2f}[/b]", halign="right",
                                size_hint_x=None, width=dp(86)))
            c.add_widget(row)
        self.res.add_widget(c)

    def add_error(self, a, msg):
        c = Card(bg=[0.25, 0.1, 0.12, 1])
        c.add_widget(Txt(text=f"[color={GRAY}]{a[-40:]}[/color]"))
        c.add_widget(Txt(text=f"[color=ff7b7b][b]Error:[/b] {msg}[/color]"))
        self.res.add_widget(c)

    def finish(self, msg):
        self.status.text = msg
        self.calc.disabled = False
        self.calc.opacity = 1


SteamApp().run()
