import argparse
import base64
import csv
import io
import json
import math
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from statistics import linear_regression, mean, median, stdev
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from scipy.stats import t


ROOT = Path(__file__).resolve().parents[1]
SIZES = tuple(range(1, 7))
MODES = {"distance": "Remoto", "presentiel": "Presencial"}
STIMULI = {"digits": "Dígitos", "symbols": "Símbolos abstratos"}
RT_FLAGS = {
    "focus_lost": "perda de foco",
    "timeout": "omissão, entra como erro",
    "invalid_rt": "tempo ausente ou inválido",
    "out_of_range": "tempo fora do intervalo",
    "too_fast": "resposta abaixo de 150 ms",
}


@dataclass(frozen=True)
class TrialRT:
    number: str
    size: int
    target: str
    response: str
    correct: bool
    focus_lost: bool
    original_ms: str
    included_ms: float | None
    status: str


@dataclass
class Session:
    email: str
    order: tuple
    mode: str
    stimulus: str
    times: dict
    accuracy: dict
    trials: list[TrialRT]

    @property
    def contrast(self):
        return self.times[6] - self.times[2]


@dataclass(frozen=True)
class TargetProfile:
    present: tuple
    absent: tuple
    present_fit: tuple
    absent_fit: tuple
    combined_fit: tuple


def read_table(path, delimiter):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def read_identities(path):
    if not path.exists():
        return {}
    identities = {}
    for row in read_table(path, "\t"):
        instant = row.get("recebido_em_utc")
        # The private spreadsheet export prefixes potentially formula-like text.
        email = re.sub(r"^'(?=[=+\-@])", "", row["email"]).strip().casefold()
        if email and instant:
            try:
                received = datetime.fromisoformat(instant)
            except ValueError:
                continue
            if received.tzinfo is not None:
                identities[row["session_id"]] = (email, received)
    return identities


def reaction_time(row):
    if row["focus_lost"] == "true":
        return "focus_lost", None
    if row["response"] == "timeout":
        return "timeout", None
    try:
        value = float(row.get("rt_ms", "").replace(",", "."))
    except (AttributeError, ValueError):
        return "invalid_rt", None
    if not math.isfinite(value) or value < 0 or value > 4000:
        return "out_of_range", None
    if value < 150:
        return "too_fast", None
    if row["correct"] != "true":
        return "incorrect", None
    return "included", value


def evaluate(path, phase, identities, rejected_trials):
    match = re.fullmatch(r"sternberg-(pilot|study)-(distance|presentiel)-(digits|symbols)-([0-9a-f-]+)\.csv", path.name)
    if not match:
        return None, "desconhecida", "nome de arquivo inválido"
    file_phase, mode, stimulus, session_id = match.groups()
    rows = read_table(path, ";")
    if not rows:
        return None, mode, "CSV vazio"
    identifiers = {"session_id": session_id, "session_type": phase, "mode": mode, "stimulus_type": stimulus}
    if file_phase != phase or any(any(row.get(key) != value for key, value in identifiers.items()) for row in rows):
        return None, mode, "metadados inconsistentes"
    trials = [row for row in rows if row.get("trial_phase") == "test"]
    if any(row.get("protocol_version") != "5" for row in rows):
        return None, mode, "versão de protocolo diferente"
    if len(trials) != 36 or any(row.get("session_status") != "complete" for row in rows):
        return None, mode, "sessão incompleta"
    sizes = Counter(row.get("set_size") for row in trials)
    if sizes != Counter({str(size): 6 for size in SIZES}):
        return None, mode, "distribuição de ensaios inválida"
    if any(row.get("correct") not in {"true", "false"} or row.get("focus_lost") not in {"true", "false"} or
           row.get("response") not in {"oui", "non", "timeout"} for row in trials):
        return None, mode, "campos de resposta inconsistentes"
    identity = identities.get(session_id)
    if not identity:
        return None, mode, "identificação ou data ausente"

    responses = defaultdict(list)
    correct_times = defaultdict(list)
    processed = []
    for row in trials:
        size = int(row["set_size"])
        status, rt = reaction_time(row)
        correct = row["correct"] == "true"
        if status in RT_FLAGS:
            rejected_trials[(mode, RT_FLAGS[status])] += 1
        if status in {"included", "incorrect", "timeout"}:
            responses[size].append(status == "included")
        if rt is not None:
            correct_times[size].append(rt)
        processed.append(TrialRT(
            row.get("trial", ""), size, row.get("target_present", ""), row["response"],
            correct, row["focus_lost"] == "true", row.get("rt_ms") or "", rt, status,
        ))

    if any(len(correct_times[size]) < 3 for size in (2, 6)):
        return None, mode, "menos de três acertos válidos em dois ou seis itens"
    email, received = identity
    times = {size: median(values) for size, values in correct_times.items() if values}
    scores = {size: mean(values) for size, values in responses.items() if values}
    return Session(email, (received, session_id), mode, stimulus, times, scores, processed), mode, None


def select_sessions(data, pilot_id):
    identities = read_identities(data / "identificacao" / "participantes.tsv")
    rejected_sessions = Counter()
    rejected_trials = Counter()
    candidates = []
    files = sorted((data / "coleta").glob("sternberg-*.csv"))
    for path in files:
        session, mode, error = evaluate(path, "study", identities, rejected_trials)
        if session:
            candidates.append(session)
        else:
            rejected_sessions[(mode, error)] += 1

    main = {}
    for candidate in sorted(candidates, key=lambda x: x.order):
        if candidate.email in main:
            rejected_sessions[(candidate.mode, "participação duplicada")] += 1
        else:
            main[candidate.email] = candidate
    digits = [item for item in main.values() if item.stimulus == "digits"]

    extra = []
    pilot_note = "Piloto sem seleção para a análise de sensibilidade."
    if pilot_id:
        matches = list((data / "piloto").glob(f"sternberg-pilot-*-{pilot_id}.csv"))
        if len(matches) == 1:
            pilot, _, error = evaluate(matches[0], "pilot", identities, Counter())
            if not pilot:
                pilot_note = f"Piloto fora da sensibilidade: {error}."
            elif pilot.email in main:
                pilot_note = "O piloto coincide com uma pessoa da coleta principal."
            elif pilot.stimulus != "digits":
                pilot_note = "O piloto escolhido usou símbolos abstratos."
            else:
                extra.append(pilot)
                pilot_note = "Inclui um piloto de dígitos, separado na origem e de participante distinto."
        elif not matches:
            pilot_note = "O CSV do piloto escolhido ainda não está disponível."
        else:
            pilot_note = "Há mais de um arquivo para o piloto escolhido."
    return files, list(main.values()), digits, extra, pilot_note, rejected_sessions, rejected_trials


def mean_ci(values):
    if not values:
        return None, None
    average = mean(values)
    if len(values) == 1:
        return average, None
    error = t.ppf(0.975, len(values) - 1) * stdev(values) / math.sqrt(len(values))
    return average, (average - error, average + error)


def statistics(sessions):
    return mean_ci([row.contrast for row in sessions])


def target_models(sessions, sizes, summarize=mean):
    models = []
    for session in sessions:
        cells = defaultdict(list)
        for trial in session.trials:
            if trial.included_ms is not None:
                cells[trial.size, trial.target].append(trial.included_ms)
        if any(not cells[size, target] for size in sizes for target in ("true", "false")):
            continue
        yes = tuple(summarize(cells[size, "true"]) for size in sizes)
        no = tuple(summarize(cells[size, "false"]) for size in sizes)
        pooled = tuple((positive + negative) / 2 for positive, negative in zip(yes, no))
        models.append(TargetProfile(yes, no, *(linear_regression(sizes, values) for values in (yes, no, pooled))))
    return models


def slope_rows(models, range_label):
    def row(label, values, intercepts=()):
        slope, ci = mean_ci(values)
        return (range_label, label, len(values), number(slope), interval_text(ci, "ms/dígito"),
                number(mean(intercepts)) if intercepts else "—")

    return [
        row(label, [fit.slope for fit in fits], [fit.intercept for fit in fits])
        for label, fits in (
            ("Alvos combinados", [profile.combined_fit for profile in models]),
            ("Alvo presente", [profile.present_fit for profile in models]),
            ("Alvo ausente", [profile.absent_fit for profile in models]),
        )
    ] + [row("Diferença ausente − presente",
             [profile.absent_fit.slope - profile.present_fit.slope for profile in models])]


def export_reaction_times(output, selected, extra):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(("session_id", "session_type", "mode", "stimulus_type", "trial", "set_size",
                     "target_present", "response", "correct", "focus_lost", "rt_ms_original",
                     "rt_ms_analysis", "rt_status"))
    total = used = 0
    for phase, sessions in (("study", selected), ("pilot", extra)):
        for session in sessions:
            for trial in session.trials:
                included = trial.included_ms
                writer.writerow((session.order[1], phase, session.mode, session.stimulus,
                                 trial.number, trial.size, trial.target, trial.response,
                                 str(trial.correct).lower(), str(trial.focus_lost).lower(), trial.original_ms,
                                 str(included).replace(".", ",") if included is not None else "", trial.status))
                total += 1
                used += included is not None
    write_atomic(output / "tempos-de-reacao.csv", buffer.getvalue().encode("utf-8-sig"))
    return total, used


def by_size(sessions):
    return [
        (
            size,
            [row.times[size] for row in sessions if size in row.times],
            [row.accuracy[size] for row in sessions if size in row.accuracy],
        )
        for size in SIZES
    ]


def number(value, digits=1):
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")


def interval_text(interval, unit="ms"):
    return "—" if interval is None else f"{number(interval[0])} a {number(interval[1])} {unit}"


def plot_curve(primary, sensitivity):
    fig, axis = plt.subplots(figsize=(8, 3.6), layout="constrained")
    for sample, label, color, shape in (
        (primary, "Coleta principal", "#285f4d", "o"),
        (sensitivity, "Com o piloto", "#98581b", "s"),
    ):
        points = [(size, mean(times)) for size, times, _ in by_size(sample) if times]
        if points:
            xs, ys = zip(*points)
            axis.plot(xs, ys, color=color, marker=shape, label=label, linewidth=1.8)
    axis.set(xlabel="Dígitos na sequência", ylabel="Tempo de resposta (ms)", xticks=SIZES)
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", alpha=0.25)
    if primary or sensitivity:
        axis.legend(frameon=False)
    else:
        axis.text(0.5, 0.5, "Aguardando sessões válidas", ha="center", transform=axis.transAxes)
    return png(fig)


def plot_target_curve(models):
    fig, axis = plt.subplots(figsize=(8, 3.6), layout="constrained")
    if models:
        for series, label, color, fill in (
            ([profile.present for profile in models], "Alvo presente", "#285f4d", "#285f4d"),
            ([profile.absent for profile in models], "Alvo ausente", "#98581b", "none"),
        ):
            averaged = [mean(values) for values in zip(*series)]
            axis.plot(SIZES, averaged, color=color, marker="o", markerfacecolor=fill, markersize=7,
                      linestyle="none", label=label)
        slope = mean(profile.combined_fit.slope for profile in models)
        intercept = mean(profile.combined_fit.intercept for profile in models)
        axis.plot(SIZES, [intercept + slope * size for size in SIZES], color="#445852", linewidth=1.6,
                  label="Reta ajustada aos alvos combinados")
        axis.legend(frameon=False)
    else:
        axis.text(0.5, 0.5, "Aguardando dados nas duas condições", ha="center", transform=axis.transAxes)
    axis.set(xlabel="Dígitos na sequência", ylabel="Tempo de reação médio (ms)", xticks=SIZES)
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", alpha=0.25)
    return png(fig)


def png(fig):
    with io.BytesIO() as buffer:
        fig.savefig(buffer, format="png", dpi=150)
        plt.close(fig)
        return buffer.getvalue()


def table(headers, rows):
    head = "".join(f"<th scope='col'>{escape(str(value))}</th>" for value in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row) + "</tr>" for row in rows)
    return f"<div class='table'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def write_atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
        temporary = Path(stream.name)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def report_snapshot(files, digits, models, exclusions, date):
    def estimate(values):
        if len(values) < 3:
            return None
        average, interval = mean_ci(values)
        return {"value": round(average, 1), "ci": [round(bound, 1) for bound in interval]}

    snapshot = {
        "date": date,
        "study_sessions": len(files),
        "excluded_sessions": sum(exclusions.values()),
        "participants": len(digits),
        "fit_participants": len(models),
        "contrast": estimate([session.contrast for session in digits]),
        "quality": None,
        "slopes": None,
        "curve": [],
    }
    if len(digits) >= 3:
        counts = Counter(trial.status for session in digits for trial in session.trials)
        snapshot["quality"] = {
            "trials": sum(counts.values()),
            "valid_correct": counts["included"],
            "incorrect": counts["incorrect"],
            "timeouts": counts["timeout"],
            "other_exclusions": sum(counts.values()) - counts["included"] - counts["incorrect"] - counts["timeout"],
        }
    if len(models) >= 3:
        snapshot["slopes"] = {
            "combined": estimate([model.combined_fit.slope for model in models]),
            "present": estimate([model.present_fit.slope for model in models]),
            "absent": estimate([model.absent_fit.slope for model in models]),
            "difference": estimate([model.absent_fit.slope - model.present_fit.slope for model in models]),
            "combined_intercept": round(mean(model.combined_fit.intercept for model in models), 1),
        }
        snapshot["curve"] = [
            {
                "size": size,
                "present": round(mean(model.present[index] for model in models), 1),
                "absent": round(mean(model.absent[index] for model in models), 1),
            }
            for index, size in enumerate(SIZES)
        ]
    return snapshot


def render(data, pilot_id):
    files, selected, digits, extra, pilot_note, exclusions, trials = select_sessions(data, pilot_id)
    variants = [("Coleta principal", digits)]
    if extra:
        variants.append(("Sensibilidade com o piloto", digits + extra))
    comparison = []
    for label, sessions in variants:
        delta, ci = statistics(sessions)
        slopes = [linear_regression(tuple(sorted(row.times)), tuple(row.times[size] for size in sorted(row.times))).slope for row in sessions]
        comparison.append((label, len(sessions), number(delta), interval_text(ci), number(mean(slopes)) if slopes else "—"))
    exclusions_html = table(
        ["Modalidade", "Motivo", "Sessões"],
        [(MODES.get(mode, mode), reason, count) for (mode, reason), count in sorted(exclusions.items())],
    ) if exclusions else "<p>Nenhuma sessão da coleta principal foi excluída.</p>"
    trial_html = table(
        ["Modalidade", "Ocorrência nos ensaios", "Total"],
        [(MODES.get(mode, mode), reason, count) for (mode, reason), count in sorted(trials.items())],
    ) if trials else ""
    groups = []
    for stimulus, label in STIMULI.items():
        for mode, name in MODES.items():
            group = [row for row in selected if row.stimulus == stimulus and row.mode == mode]
            if group:
                groups.append((label, name, len(group), number(mean(item.contrast for item in group))))
    groups_html = table(["Estímulo", "Modalidade", "Pessoas", "Diferença média 6 − 2 (ms)"], groups)
    details = table(
        ["Dígitos", "Pessoas com tempo", "Acerto médio", "Tempo médio das medianas (ms)"],
        [(size, len(times), number(mean(scores) * 100) + "%" if scores else "—", number(mean(times)) if times else "—")
         for size, times, scores in by_size(digits)],
    )
    contrast = table(["Análise de dígitos", "Pessoas", "Diferença média 6 − 2 (ms)", "IC 95%", "Inclinação das medianas (ms/dígito)"], comparison)
    models = target_models(digits, SIZES)
    without_one = target_models(digits, SIZES[1:])
    median_models = target_models(digits, SIZES, summarize=median)
    pooled_slopes = [profile.combined_fit.slope for profile in models]
    pooled_slope, pooled_ci = mean_ci(pooled_slopes)
    absent_present = [profile.absent_fit.slope - profile.present_fit.slope for profile in models]
    difference, difference_ci = mean_ci(absent_present)
    difference_2_6, difference_2_6_ci = mean_ci(
        [profile.absent_fit.slope - profile.present_fit.slope for profile in without_one],
    )
    median_slope = mean(profile.combined_fit.slope for profile in median_models) if median_models else None
    leave_one_out = [(sum(pooled_slopes) - value) / (len(pooled_slopes) - 1) for value in pooled_slopes] if len(pooled_slopes) > 1 else []
    sensitivity_text = (
        f"Com medianas por condição, a inclinação combinada foi {number(median_slope)} ms/dígito. "
        f"Ao retirar uma pessoa por vez, a inclinação variou de {number(min(leave_one_out))} a {number(max(leave_one_out))} ms/dígito."
    ) if leave_one_out else ""
    sternberg_table = table(
        ["Tamanhos", "Condição", "Pessoas", "Inclinação (ms/dígito)", "IC 95%", "Intercepto (ms)"],
        slope_rows(models, "1 a 6") + slope_rows(without_one, "2 a 6"),
    )
    output = data / "analise"
    output.mkdir(parents=True, exist_ok=True)
    rt_rows, rt_used = export_reaction_times(output, selected, extra)
    chart = plot_curve(digits, digits + extra if extra else [])
    write_atomic(output / "tempos-por-tamanho.png", chart)
    source = base64.b64encode(chart).decode("ascii")
    target_chart = plot_target_curve(models)
    write_atomic(output / "curva-sternberg.png", target_chart)
    target_source = base64.b64encode(target_chart).decode("ascii")
    now = datetime.now(ZoneInfo("Europe/Paris"))
    snapshot = report_snapshot(files, digits, models, exclusions, now.date().isoformat())
    write_atomic(output / "resume-rapport.json", json.dumps(snapshot, indent=2, allow_nan=False).encode("utf-8"))
    updated = now.strftime("%d/%m/%Y às %H:%M")
    html = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="180">
<title>Análise preliminar · Sternberg</title>
<style>
body {{ font: 16px/1.55 system-ui, sans-serif; color: #172a22; background: #f3f6f3; margin: 0; }}
main {{ max-width: 860px; padding: 2rem 1rem 3rem; margin: auto; }}
h1 {{ font: 400 clamp(2rem, 5vw, 3rem) Georgia, serif; margin-bottom: .35rem; }}
h2 {{ font-size: 1.3rem; margin: 1.6rem 0 .45rem; }}
p {{ margin: .45rem 0 .9rem; }}
.meta {{ color: #40594e; }}
a {{ color: #285f4d; }}
.table {{ overflow-x: auto; margin: .7rem 0 1rem; }}
table {{ border-collapse: collapse; width: 100%; background: #fff; }}
th, td {{ border-bottom: 1px solid #d5e0d9; padding: .5rem .65rem; text-align: left; }}
th {{ background: #e3ebe5; }}
figure {{ margin: .7rem 0 1rem; }}
img {{ width: 100%; height: auto; }}
</style></head>
<body><main>
<h1>Análise preliminar de Sternberg</h1>
<p class="meta">Atualizado em {updated}, horário de Paris.</p>
<p><strong>{len(digits)} de 10</strong> participantes válidos na análise principal de dígitos. {len(files)} CSVs recebidos na coleta principal.</p>
<h2>Seis versus dois dígitos</h2>
{contrast}
<p>{escape(pilot_note)}</p>
<p>O contraste é calculado dentro de cada participante. Os intervalos usam a distribuição t de Student. A inclusão do piloto é uma análise exploratória feita em paralelo à análise principal.</p>
<h2>Tempo de resposta por tamanho</h2>
<figure><img alt="Curva da média das medianas de tempo das respostas corretas, por tamanho da sequência" src="data:image/png;base64,{source}"></figure>
{details}
<h2>Análise no formato de Sternberg</h2>
<p>Para cada pessoa, calculamos a média dos tempos corretos para cada tamanho e condição. As retas usam quadrados mínimos, e as inclinações são resumidas entre pessoas. O modelo combinado dá o mesmo peso às duas condições de alvo.</p>
<figure><img alt="Tempos médios com alvo presente e ausente, com uma reta ajustada aos alvos combinados" src="data:image/png;base64,{target_source}"></figure>
{sternberg_table}
<p>Um ajuste exige pelo menos um tempo válido em cada tamanho e condição do intervalo. Os ajustes de 2 a 6 dígitos mostram quanto a comparação depende do caso de um só dígito.</p>
<p>O intercepto é o tempo previsto para uma sequência de tamanho zero, uma extrapolação que reúne os componentes constantes do modelo.</p>
<p>{escape(sensitivity_text)}</p>
<p>Sternberg encontrou 37,9 ms por dígito no experimento de 1966. A referência é descritiva, dadas as diferenças de procedimento e o tamanho atual da amostra. <a href="https://doi.org/10.1126/science.153.3736.652">Artigo original</a></p>
<h2>Condições observadas na coleta</h2>
{groups_html}
<h2>Controle de qualidade</h2>
<p>Dos {rt_rows} ensaios das sessões selecionadas, {rt_used} têm um tempo elegível para análise. O arquivo mantém o tempo original, o tempo usado e o motivo da exclusão. <a href="tempos-de-reacao.csv">CSV de tempos de reação</a></p>
{exclusions_html}
{trial_html}
</main></body></html>"""
    write_atomic(output / "painel.html", html.encode("utf-8"))
    delta, ci = statistics(digits)
    combined, combined_ci = statistics(digits + extra)
    print(json.dumps({
        "study_files": len(files), "primary_n": len(digits), "primary_delta_ms": delta, "primary_ci_ms": ci,
        "pilot_included": bool(extra), "pilot_status": pilot_note, "sensitivity_n": len(digits + extra),
        "sensitivity_delta_ms": combined, "sensitivity_ci_ms": combined_ci,
        "rt_rows": rt_rows, "rt_used": rt_used, "sternberg_n": len(models),
        "sternberg_pooled_slope": pooled_slope, "sternberg_pooled_ci": pooled_ci,
        "sternberg_present_slope": mean(profile.present_fit.slope for profile in models) if models else None,
        "sternberg_absent_slope": mean(profile.absent_fit.slope for profile in models) if models else None,
        "sternberg_absent_minus_present": difference, "sternberg_difference_ci": difference_ci,
        "sternberg_2_6_n": len(without_one), "sternberg_difference_2_6": difference_2_6,
        "sternberg_difference_2_6_ci": difference_2_6_ci,
        "sternberg_median_slope": median_slope,
        "sternberg_leave_one_out": [min(leave_one_out), max(leave_one_out)] if leave_one_out else None,
        "session_exclusions": sum(exclusions.values()), "panel": str((output / "painel.html").resolve()),
    }))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Met à jour le rapport privé de la collecte Sternberg.")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    options = parser.parse_args()
    config = options.data_dir / ".analysis-local.json"
    settings = json.loads(config.read_text(encoding="utf-8-sig")) if config.exists() else {}
    render(options.data_dir, settings.get("pilot_session"))
