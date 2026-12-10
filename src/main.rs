//! Lingua Engine — native desktop instrument. No browser, no CSS, no localhost.
//! Rust + iced (wgpu) + cosmic-text (HarfRust shaping for Devanagari).

use iced::widget::{button, column, container, row, scrollable, text, text_input, Space};
use iced::{font, Background, Border, Color, Element, Fill, Font, Length, Theme};
use lingua_engine::dictionary::DictionaryEngine;
use lingua_engine::grammar::{self, Verdict};
use lingua_engine::pack::PackRegistry;
use lingua_engine::translate;
use lingua_engine::translit::{devanagari_to_roman, roman_to_devanagari};
use std::collections::HashMap;

// ---- "Ink & Saffron": warm lamp-lit paper on near-black, one saffron accent ----
const INK: Color = Color::from_rgb(0.078, 0.067, 0.059);
const RAIL: Color = Color::from_rgb(0.055, 0.047, 0.043);
const PAPER: Color = Color::from_rgb(0.953, 0.918, 0.847);
const DIM: Color = Color::from_rgb(0.62, 0.58, 0.52);
const SAFFRON: Color = Color::from_rgb(0.91, 0.64, 0.24);
const BAD: Color = Color::from_rgb(0.85, 0.33, 0.25);
const GOOD: Color = Color::from_rgb(0.56, 0.71, 0.45);
const LINE: Color = Color::from_rgb(0.2, 0.17, 0.15);

const SERIF: Font = Font { family: font::Family::Name("Noto Serif"), ..Font::DEFAULT };
const DEVA: Font = Font { family: font::Family::Name("Noto Serif Devanagari"), weight: font::Weight::Medium, ..Font::DEFAULT };
const SANS: Font = Font { family: font::Family::Name("Noto Sans"), ..Font::DEFAULT };

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Screen {
    Course,
    Words,
    Laws,
    Engine,
    Talk,
}

#[derive(Debug, Clone)]
enum Msg {
    Go(Screen),
    UiLang(String),
    Module(usize),
    DrillIn(usize, usize, String),
    DrillCheck(usize, usize),
    Tile(usize, usize, String),
    TileReset(usize, usize),
    DictQ(String),
    Ime(String),
    LawsLang(String),
    EngLang(String),
    EngIn(String),
    EngApply,
    TalkA(String),
    TalkB(String),
    SendA,
    SendB,
    Swap,
}

struct ChatMsg {
    from_a: bool,
    tgt: String,
    translit: String,
    src: String,
    engine: &'static str,
    gloss: Vec<(String, String)>,
}

struct App {
    reg: PackRegistry,
    dict: DictionaryEngine,
    screen: Screen,
    ui_lang: String,
    module: usize,
    drill_in: HashMap<(usize, usize), String>,
    drill_ok: HashMap<(usize, usize), bool>,
    slots: HashMap<(usize, usize), Vec<String>>,
    dict_q: String,
    ime: String,
    laws_lang: String,
    eng_lang: String,
    eng_in: String,
    talk_a: String,
    talk_b: String,
    a_lang: String,
    b_lang: String,
    log: Vec<ChatMsg>,
}

impl App {
    fn new() -> Self {
        let root = lingua_engine::find_root();
        let reg = PackRegistry::load_from(&root);
        let dict = DictionaryEngine::open(&root, &reg);
        Self {
            reg,
            dict,
            screen: Screen::Course,
            ui_lang: "en".into(),
            module: 0,
            drill_in: HashMap::new(),
            drill_ok: HashMap::new(),
            slots: HashMap::new(),
            dict_q: String::new(),
            ime: String::new(),
            laws_lang: "hi".into(),
            eng_lang: "hi".into(),
            eng_in: String::new(),
            talk_a: String::new(),
            talk_b: String::new(),
            a_lang: "en".into(),
            b_lang: "hi".into(),
            log: Vec::new(),
        }
    }

    fn verdict(&self) -> Option<Verdict> {
        if self.eng_in.trim().is_empty() {
            None
        } else {
            Some(grammar::validate(&self.reg, &self.eng_in, &self.eng_lang, &self.ui_lang))
        }
    }

    fn send(&mut self, from_a: bool) {
        let (text, src, tgt) = if from_a {
            (std::mem::take(&mut self.talk_a), self.a_lang.clone(), self.b_lang.clone())
        } else {
            (std::mem::take(&mut self.talk_b), self.b_lang.clone(), self.a_lang.clone())
        };
        if text.trim().is_empty() {
            return;
        }
        let t = translate::translate(&self.dict, &text, &src, &tgt);
        self.log.insert(
            0,
            ChatMsg {
                from_a,
                tgt: t.tgt_text,
                translit: t.translit,
                src: t.src_text,
                engine: t.engine,
                gloss: t.gloss.into_iter().filter(|g| !g.meaning.is_empty()).map(|g| (format!("{} ({})", g.token, g.translit), g.meaning)).collect(),
            },
        );
    }
}

fn update(app: &mut App, msg: Msg) {
    match msg {
        Msg::Go(s) => app.screen = s,
        Msg::UiLang(l) => app.ui_lang = l,
        Msg::Module(i) => app.module = i,
        Msg::DrillIn(m, d, v) => {
            app.drill_ok.remove(&(m, d));
            app.drill_in.insert((m, d), v);
        }
        Msg::DrillCheck(m, d) => {
            let Some(course) = app.reg.courses.first() else { return };
            let drill = &course.modules[m].drills[d];
            let ok = if drill.kind == "slot_build" {
                app.slots.get(&(m, d)).map(|v| v.join(" ")).as_deref() == Some(drill.expected_target.as_str())
            } else {
                let raw = app.drill_in.get(&(m, d)).cloned().unwrap_or_default();
                let low = raw.trim().to_lowercase();
                roman_to_devanagari(&low) == drill.expected_target
                    || raw.trim() == drill.expected_target
                    || drill.accepted_roman.iter().any(|a| a.to_lowercase() == low)
            };
            app.drill_ok.insert((m, d), ok);
        }
        Msg::Tile(m, d, t) => {
            app.drill_ok.remove(&(m, d));
            app.slots.entry((m, d)).or_default().push(t);
        }
        Msg::TileReset(m, d) => {
            app.drill_ok.remove(&(m, d));
            app.slots.remove(&(m, d));
        }
        Msg::DictQ(q) => app.dict_q = q,
        Msg::Ime(q) => app.ime = q,
        Msg::LawsLang(l) => app.laws_lang = l,
        Msg::EngLang(l) => app.eng_lang = l,
        Msg::EngIn(s) => app.eng_in = s,
        Msg::EngApply => {
            if let Some(v) = app.verdict() {
                app.eng_in = v.corrected;
            }
        }
        Msg::TalkA(s) => app.talk_a = s,
        Msg::TalkB(s) => app.talk_b = s,
        Msg::SendA => app.send(true),
        Msg::SendB => app.send(false),
        Msg::Swap => std::mem::swap(&mut app.a_lang, &mut app.b_lang),
    }
}

// ------------------------------------------------------------------ styling helpers
fn label<'a>(s: impl Into<String>) -> iced::widget::Text<'a> {
    text(s.into()).font(SANS).size(15).color(DIM)
}
fn body<'a>(s: impl Into<String>) -> iced::widget::Text<'a> {
    text(s.into()).font(SERIF).size(19).color(PAPER)
}
fn big_deva<'a>(s: impl Into<String>, size: u32) -> iced::widget::Text<'a> {
    text(s.into()).font(DEVA).size(size as f32).color(PAPER)
}
fn heading<'a>(s: impl Into<String>) -> iced::widget::Text<'a> {
    text(s.into()).font(SERIF).size(34).color(PAPER)
}
fn hr<'a>() -> Element<'a, Msg> {
    container(Space::new()).width(Fill).height(1).style(|_| container::Style { background: Some(Background::Color(LINE)), ..Default::default() }).into()
}

fn flat(active: bool) -> impl Fn(&Theme, button::Status) -> button::Style {
    move |_, st| {
        let hover = matches!(st, button::Status::Hovered | button::Status::Pressed);
        button::Style {
            background: None,
            text_color: if active { SAFFRON } else if hover { PAPER } else { DIM },
            border: Border::default(),
            ..button::Style::default()
        }
    }
}

fn solid(accent: Color) -> impl Fn(&Theme, button::Status) -> button::Style {
    move |_, st| {
        let hover = matches!(st, button::Status::Hovered | button::Status::Pressed);
        button::Style {
            background: Some(Background::Color(if hover { PAPER } else { accent })),
            text_color: INK,
            border: Border { radius: 2.0.into(), ..Border::default() },
            ..button::Style::default()
        }
    }
}

fn outline() -> impl Fn(&Theme, button::Status) -> button::Style {
    |_, st| {
        let hover = matches!(st, button::Status::Hovered | button::Status::Pressed);
        button::Style {
            background: None,
            text_color: if hover { SAFFRON } else { PAPER },
            border: Border { color: if hover { SAFFRON } else { LINE }, width: 1.0, radius: 2.0.into() },
            ..button::Style::default()
        }
    }
}

fn field(s: &text_input::Status) -> text_input::Style {
    let focused = matches!(s, text_input::Status::Focused { .. });
    text_input::Style {
        background: Background::Color(RAIL),
        border: Border { color: if focused { SAFFRON } else { LINE }, width: 1.0, radius: 2.0.into() },
        icon: DIM,
        placeholder: Color { a: 0.5, ..DIM },
        value: PAPER,
        selection: Color { a: 0.35, ..SAFFRON },
    }
}

fn input<'a>(ph: &str, v: &str, f: impl Fn(String) -> Msg + 'a) -> text_input::TextInput<'a, Msg> {
    text_input(ph, v).on_input(f).font(SERIF).size(20).padding(12).style(|_, s| field(&s))
}

fn pick<'a>(opts: &[(&str, &str)], current: &str, f: impl Fn(String) -> Msg) -> Element<'a, Msg> {
    let mut r = row![].spacing(18);
    for (code, name) in opts {
        r = r.push(button(text(name.to_string()).font(SANS).size(15)).padding([4, 0]).style(flat(*code == current)).on_press(f(code.to_string())));
    }
    r.into()
}

// ------------------------------------------------------------------ screens
fn view(app: &App) -> Element<'_, Msg> {
    let nav = [
        (Screen::Course, "Crash Course", "क्रैश कोर्स"),
        (Screen::Words, "Words", "शब्द"),
        (Screen::Laws, "Laws", "नियम"),
        (Screen::Engine, "Sentence Engine", "वाक्य जाँच"),
        (Screen::Talk, "Talk", "बातचीत"),
    ];
    let mut rail = column![
        text("lingua").font(SERIF).size(30).color(SAFFRON),
        label("offline · open source"),
        Space::new().height(28),
    ]
    .spacing(4);
    for (s, en, hi) in nav {
        let active = app.screen == s;
        rail = rail.push(
            button(column![text(en).font(SERIF).size(19), text(hi).font(DEVA).size(14)].spacing(1))
                .padding([8, 0])
                .style(flat(active))
                .on_press(Msg::Go(s)),
        );
    }
    rail = rail.push(Space::new().height(Fill));
    rail = rail.push(label("laws shown in"));
    rail = rail.push(pick(&[("en", "EN"), ("hi", "हिं"), ("hi-Latn", "Hinglish")], &app.ui_lang, Msg::UiLang));
    rail = rail.push(label(format!("{} entries indexed", app.dict.total_entries())));

    let page: Element<Msg> = match app.screen {
        Screen::Course => course(app),
        Screen::Words => words(app),
        Screen::Laws => laws(app),
        Screen::Engine => engine(app),
        Screen::Talk => talk(app),
    };

    row![
        container(rail).width(210).height(Fill).padding(24).style(|_| container::Style { background: Some(Background::Color(RAIL)), ..Default::default() }),
        container(scrollable(container(page).padding([28, 44]).max_width(980))).width(Fill).height(Fill),
    ]
    .into()
}

fn tab_style(active: bool) -> Box<dyn Fn(&Theme, button::Status) -> button::Style> {
    if active {
        Box::new(solid(SAFFRON))
    } else {
        Box::new(outline())
    }
}

fn course(app: &App) -> Element<'_, Msg> {
    let Some(c) = app.reg.courses.first() else { return body("No course pack found in packs/courses/.").into() };
    let m = app.module.min(c.modules.len() - 1);
    let module = &c.modules[m];

    let mut tabs = row![].spacing(6);
    for (i, md) in c.modules.iter().enumerate() {
        tabs = tabs.push(button(text(format!("{}", md.index)).font(SERIF).size(20)).width(44).padding(8).style(tab_style(i == m)).on_press(Msg::Module(i)));
    }

    let mut col = column![
        label(format!("{} · {} min", c.title, c.duration_min)),
        heading(module.title.clone()),
        tabs,
        hr(),
        label("THE PATTERN"),
        text(module.pattern_formula.clone()).font(SERIF).size(22).color(SAFFRON),
    ]
    .spacing(14);
    for p in &module.key_points {
        col = col.push(body(format!("—  {p}")));
    }
    col = col.push(hr()).push(label("SEE IT"));
    for e in &module.examples {
        col = col.push(
            row![
                big_deva(e.target.clone(), 34).width(Length::FillPortion(3)),
                column![
                    text(e.translit.clone()).font(SERIF).size(20).color(SAFFRON),
                    label(format!("“{}”  →  {}", e.literal, e.natural)),
                ]
                .width(Length::FillPortion(4))
                .spacing(2),
            ]
            .spacing(20),
        );
    }
    col = col.push(hr()).push(label("TRY IT"));
    for (d, drill) in module.drills.iter().enumerate() {
        let key = (m, d);
        let mut block = column![body(drill.prompt.clone())].spacing(10);
        if drill.kind == "slot_build" {
            let mut tiles = row![].spacing(8);
            for t in &drill.tiles {
                tiles = tiles.push(button(text(t.clone()).font(DEVA).size(24)).padding([6, 14]).style(outline()).on_press(Msg::Tile(m, d, t.clone())));
            }
            let built = app.slots.get(&key).map(|v| v.join(" ")).unwrap_or_default();
            block = block.push(tiles).push(
                row![
                    container(big_deva(if built.is_empty() { "·  ·  ·".to_string() } else { built }, 30))
                        .width(Fill)
                        .padding(10)
                        .style(|_| container::Style { border: Border { color: LINE, width: 1.0, radius: 2.0.into() }, ..Default::default() }),
                    button(text("clear").font(SANS).size(15)).padding([8, 14]).style(outline()).on_press(Msg::TileReset(m, d)),
                    button(text("check").font(SANS).size(15)).padding([8, 18]).style(solid(SAFFRON)).on_press(Msg::DrillCheck(m, d)),
                ]
                .spacing(8),
            );
        } else {
            let v = app.drill_in.get(&key).cloned().unwrap_or_default();
            let live = roman_to_devanagari(&v.trim().to_lowercase());
            block = block.push(
                row![
                    input("type it the way it sounds…", &v, move |s| Msg::DrillIn(m, d, s)).on_submit(Msg::DrillCheck(m, d)).width(Fill),
                    button(text("check").font(SANS).size(15)).padding([12, 18]).style(solid(SAFFRON)).on_press(Msg::DrillCheck(m, d)),
                ]
                .spacing(8),
            );
            if !v.trim().is_empty() {
                block = block.push(big_deva(live, 34));
            }
        }
        if let Some(ok) = app.drill_ok.get(&key) {
            block = block.push(if *ok {
                text(format!("✓  {}", drill.expected_target)).font(DEVA).size(24).color(GOOD)
            } else {
                text(format!("not yet — {}", drill.hint)).font(SERIF).size(18).color(BAD)
            });
        }
        col = col.push(block);
    }
    col.spacing(14).into()
}

fn words(app: &App) -> Element<'_, Msg> {
    let hits = app.dict.search(&app.dict_q, 25);
    let mut col = column![
        heading("Words"),
        label("search in Devanagari, Hinglish or English — works offline"),
        input("paani · पानी · water", &app.dict_q, Msg::DictQ).width(Fill),
    ]
    .spacing(14);
    for h in hits {
        col = col.push(hr()).push(
            row![
                big_deva(h.headword, 32).width(Length::FillPortion(2)),
                column![text(h.translit).font(SERIF).size(19).color(SAFFRON), label(format!("{} · {}", h.lang, h.pos))].width(Length::FillPortion(2)),
                body(h.glosses).width(Length::FillPortion(5)),
            ]
            .spacing(16),
        );
    }
    col = col.push(Space::new().height(18)).push(hr()).push(label("TYPE HINDI WITH AN ENGLISH KEYBOARD"));
    col = col.push(input("mujhe chaay chahiye", &app.ime, Msg::Ime).width(Fill));
    col = col.push(big_deva(roman_to_devanagari(&app.ime), 40));
    col.into()
}

fn laws(app: &App) -> Element<'_, Msg> {
    let mut col = column![
        heading("Language Laws"),
        label("each law written in English, Hindi and Hinglish"),
        pick(&[("hi", "Hindi"), ("en", "English")], &app.laws_lang, Msg::LawsLang),
    ]
    .spacing(14);
    if let Some(p) = app.reg.languages.get(&app.laws_lang) {
        for law in &p.laws {
            let first = law.i18n.get(&app.ui_lang).or_else(|| law.i18n.get("en"));
            col = col.push(hr()).push(row![text(law.law_id.clone()).font(SANS).size(14).color(SAFFRON), label(format!("phase {} · {}", law.phase, law.category))].spacing(14));
            if let Some(f) = first {
                col = col.push(text(f.title.clone()).font(DEVA).size(24).color(PAPER));
            }
            for (code, name) in [("en", "English"), ("hi", "हिन्दी"), ("hi-Latn", "Hinglish")] {
                if let Some(l) = law.i18n.get(code) {
                    col = col.push(row![
                        text(name).font(DEVA).size(14).color(DIM).width(80),
                        text(l.explanation.clone()).font(DEVA).size(17).color(PAPER).width(Fill),
                    ]);
                }
            }
            for ex in &law.examples {
                col = col.push(
                    row![
                        text(format!("✗ {}", ex.invalid)).font(DEVA).size(20).color(BAD),
                        text("→").color(DIM),
                        text(format!("✓ {}", ex.valid)).font(DEVA).size(20).color(GOOD),
                    ]
                    .spacing(14),
                );
            }
        }
    }
    col.into()
}

fn engine(app: &App) -> Element<'_, Msg> {
    let mut col = column![
        heading("Sentence Engine"),
        label("deterministic: same sentence → same verdict, same law, same fix. Hinglish input is accepted for Hindi."),
        pick(&[("hi", "Hindi"), ("en", "English")], &app.eng_lang, Msg::EngLang),
        input(if app.eng_lang == "hi" { "मैं खाता हूँ सेब" } else { "He don't likes a apple" }, &app.eng_in, Msg::EngIn).size(26).width(Fill),
    ]
    .spacing(14);
    if let Some(v) = app.verdict() {
        let hindi = app.eng_lang == "hi";
        if !v.supported {
            col = col.push(label("No grammar rules installed for this language yet."));
        } else if v.valid {
            col = col.push(text("✓  grammatical").font(SERIF).size(24).color(GOOD)).push(big_deva(v.corrected, 38));
        } else {
            col = col.push(text(format!("✗  {} law{} broken", v.violations.len(), if v.violations.len() == 1 { "" } else { "s" })).font(SERIF).size(24).color(BAD));
            col = col.push(label("FIX"));
            col = col.push(big_deva(v.corrected.clone(), 36));
            if hindi {
                col = col.push(text(devanagari_to_roman(&v.corrected)).font(SERIF).size(20).color(SAFFRON));
            }
            col = col.push(button(text("apply fix").font(SANS).size(15)).padding([8, 18]).style(solid(SAFFRON)).on_press(Msg::EngApply));
            for x in v.violations {
                col = col.push(hr()).push(
                    column![
                        row![text(x.law_id).font(SANS).size(14).color(SAFFRON), text(x.title).font(DEVA).size(20).color(PAPER)].spacing(12),
                        text(x.repair_note).font(DEVA).size(17).color(PAPER),
                        text(x.explanation).font(DEVA).size(15).color(DIM),
                    ]
                    .spacing(4),
                );
            }
        }
    }
    col.into()
}

fn bubble<'a>(m: &'a ChatMsg) -> Element<'a, Msg> {
    let tint = if m.from_a { SAFFRON } else { GOOD };
    let mut c = column![
        big_deva(m.tgt.clone(), 30),
        text(m.translit.clone()).font(SERIF).size(18).color(tint),
        label(format!("“{}”  ·  {}", m.src, m.engine)),
    ]
    .spacing(3);
    if !m.gloss.is_empty() {
        c = c.push(label(m.gloss.iter().map(|(t, g)| format!("{t} = {g}")).collect::<Vec<_>>().join("   ")));
    }
    let bar = container(Space::new()).width(3).height(Fill).style(move |_| container::Style { background: Some(Background::Color(tint)), ..Default::default() });
    row![bar, container(c).padding([4, 14])].height(Length::Shrink).into()
}

fn talk(app: &App) -> Element<'_, Msg> {
    let lang_name = |c: &str| app.reg.languages.get(c).and_then(|p| p.manifest.name.get("en")).cloned().unwrap_or_else(|| c.to_string());
    let mut col = column![
        heading("Talk"),
        label("two people, one device, two languages — fully offline"),
        row![
            column![
                label(format!("person A · {}", lang_name(&app.a_lang))),
                row![
                    input("say something…", &app.talk_a, Msg::TalkA).on_submit(Msg::SendA).width(Fill),
                    button(text("send").font(SANS).size(15)).padding([12, 18]).style(solid(SAFFRON)).on_press(Msg::SendA),
                ]
                .spacing(8),
            ]
            .spacing(6)
            .width(Fill),
            button(text("⇄").size(22)).padding([10, 8]).style(flat(false)).on_press(Msg::Swap),
            column![
                label(format!("person B · {}", lang_name(&app.b_lang))),
                row![
                    input("बोलिए / type Hinglish…", &app.talk_b, Msg::TalkB).on_submit(Msg::SendB).width(Fill),
                    button(text("send").font(SANS).size(15)).padding([12, 18]).style(solid(GOOD)).on_press(Msg::SendB),
                ]
                .spacing(8),
            ]
            .spacing(6)
            .width(Fill),
        ]
        .spacing(14)
        .align_y(iced::Alignment::End),
    ]
    .spacing(14);
    for m in &app.log {
        col = col.push(bubble(m));
    }
    col.into()
}

fn theme(_: &App) -> Theme {
    Theme::custom(
        "Ink".to_string(),
        iced::theme::Palette { background: INK, text: PAPER, primary: SAFFRON, success: GOOD, warning: SAFFRON, danger: BAD },
    )
}

fn main() -> iced::Result {
    iced::application(App::new, update, view)
        .title("Lingua")
        .theme(theme)
        .default_font(SERIF)
        .window_size((1180.0, 780.0))
        .run()
}
