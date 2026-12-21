export type Locale = "tr" | "en";

const SUBJECT_LABELS: Record<Locale, Record<string, string>> = {
  tr: {
    math: "Matematik",
    physics: "Fizik",
    chemistry: "Kimya",
    biology: "Biyoloji",
    turkish: "Türkçe / Edebiyat",
    history: "Tarih",
    geography: "Coğrafya",
    philosophy: "Felsefe / Mantık",
    english: "İngilizce",
    other: "Diğer",
  },
  en: {
    math: "Math",
    physics: "Physics",
    chemistry: "Chemistry",
    biology: "Biology",
    turkish: "Turkish / Literature",
    history: "History",
    geography: "Geography",
    philosophy: "Philosophy / Logic",
    english: "English",
    other: "General",
  },
};

const DIFFICULTY_LABELS: Record<Locale, Record<string, string>> = {
  tr: { easy: "Kolay", medium: "Orta", hard: "Zor" },
  en: { easy: "Easy", medium: "Medium", hard: "Hard" },
};

const VISUAL_TYPE_LABELS: Record<Locale, Record<string, string>> = {
  tr: {
    none: "Görsel yok",
    function_graph: "Fonksiyon grafiği",
    motion_graph: "Hareket grafiği",
    statistics_chart: "İstatistik grafiği",
    titration_curve: "Titrasyon eğrisi",
    energy_diagram: "Enerji diyagramı",
    geometry: "Geometri şekli",
    free_body: "Serbest cisim diyagramı",
    incline: "Eğik düzlem",
    lever: "Kaldıraç",
    circuit: "Elektrik devresi",
    optics: "Optik diyagramı",
    magnetic_field: "Manyetik alan",
    lewis: "Lewis yapısı",
    molecular_structure: "Molekül yapısı",
    orbital_diagram: "Orbital diyagramı",
    mechanism: "Tepkime mekanizması",
    periodic_table: "Periyodik tablo",
    table: "Veri tablosu",
    unknown: "Tanımsız görsel",
  },
  en: {
    none: "No visual",
    function_graph: "Function graph",
    motion_graph: "Motion graph",
    statistics_chart: "Statistics chart",
    titration_curve: "Titration curve",
    energy_diagram: "Energy diagram",
    geometry: "Geometry figure",
    free_body: "Free-body diagram",
    incline: "Inclined plane",
    lever: "Lever",
    circuit: "Circuit",
    optics: "Optics diagram",
    magnetic_field: "Magnetic field",
    lewis: "Lewis structure",
    molecular_structure: "Molecular structure",
    orbital_diagram: "Orbital diagram",
    mechanism: "Reaction mechanism",
    periodic_table: "Periodic table",
    table: "Data table",
    unknown: "Unknown visual",
  },
};

const GEOM_KIND_LABELS: Record<Locale, Record<string, string>> = {
  tr: {
    vertex: "Köşe",
    side: "Kenar",
    angle: "Açı",
    length: "Uzunluk",
    equal_mark: "Eşitlik işareti",
    right_angle: "Dik açı",
    parallel_mark: "Paralellik",
    circle: "Çember",
    arc: "Yay",
    point: "Nokta",
    other: "Öğe",
  },
  en: {
    vertex: "Vertex",
    side: "Side",
    angle: "Angle",
    length: "Length",
    equal_mark: "Equal mark",
    right_angle: "Right angle",
    parallel_mark: "Parallel mark",
    circle: "Circle",
    arc: "Arc",
    point: "Point",
    other: "Element",
  },
};

const CIRCUIT_KIND_LABELS: Record<Locale, Record<string, string>> = {
  tr: {
    resistor: "Direnç",
    voltage_source: "Gerilim kaynağı",
    current_source: "Akım kaynağı",
    capacitor: "Kondansatör",
    inductor: "Bobin",
    wire: "İletken tel",
    switch: "Anahtar",
    ammeter: "Ampermetre",
    voltmeter: "Voltmetre",
    lamp: "Lamba",
    other: "Eleman",
  },
  en: {
    resistor: "Resistor",
    voltage_source: "Voltage source",
    current_source: "Current source",
    capacitor: "Capacitor",
    inductor: "Inductor",
    wire: "Wire",
    switch: "Switch",
    ammeter: "Ammeter",
    voltmeter: "Voltmeter",
    lamp: "Lamp",
    other: "Component",
  },
};

export function subjectLabel(subject: string, locale: Locale): string {
  return SUBJECT_LABELS[locale][subject] || subject;
}

export function difficultyLabel(diff: string, locale: Locale): string {
  return DIFFICULTY_LABELS[locale][diff] || diff;
}

export function visualTypeLabel(vtype: string, locale: Locale): string {
  return VISUAL_TYPE_LABELS[locale][vtype] || vtype;
}

export function geomKindLabel(kind: string, locale: Locale): string {
  return GEOM_KIND_LABELS[locale][kind] || kind;
}

export function circuitKindLabel(kind: string, locale: Locale): string {
  return CIRCUIT_KIND_LABELS[locale][kind] || kind;
}
