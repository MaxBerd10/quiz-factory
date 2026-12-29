import React, { useCallback, useEffect, useState } from "react";
import { get, post } from "./api.js";

/* ---------- tiny hash router: #/  #/topic/3  #/play  #/play/12  #/adaptation ---------- */
function useRoute() {
  const read = () => (window.location.hash.replace(/^#/, "") || "/").split("/").filter(Boolean);
  const [parts, setParts] = useState(read);
  useEffect(() => {
    const on = () => setParts(read());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return parts;
}
const go = (path) => { window.location.hash = path; window.scrollTo(0, 0); };

/* ---------- shared bits ---------- */
const fmt = (n) => (n == null ? "" : Number(n).toLocaleString("en-US"));
const STAGES = { pending: "Not run yet", ok: "Done", failed: "Failed" };

function Dot({ status }) {
  return <span className={`dot ${status}`} title={STAGES[status] || status} />;
}

function LevelTrack({ level, from, to, min = 1, max = 3 }) {
  const pos = (v) => `${((v - min) / (max - min)) * 100}%`;
  return (
    <div className="track" role="img" aria-label={`Level ${level} on a scale of ${min} to ${max}`}>
      <div className="track-line">
        {[1, 2, 3].map((t) => (<i key={t} className="tick" style={{ left: pos(t) }}><span>{t === 1 ? "easy" : t === 3 ? "hard" : "medium"}</span></i>))}
        {from != null && to != null && from !== to && (
          <i className="track-delta" style={{ left: pos(Math.min(from, to)), width: `${(Math.abs(to - from) / (max - min)) * 100}%` }} />
        )}
        <i className="marker" style={{ left: pos(level) }}><b>{Number(level).toFixed(1)}</b></i>
      </div>
    </div>
  );
}

function useAsync(fn, deps) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const load = useCallback(() => {
    setError(null);
    return fn().then(setData).catch((e) => setError(e.message));
  }, deps); // eslint-disable-line
  useEffect(() => { load(); }, [load]);
  return { data, error, reload: load, setData };
}

/* ---------- app shell ---------- */
export default function App() {
  const parts = useRoute();
  const [toast, setToast] = useState(null);
  const [level, setLevel] = useState(null);
  const say = useCallback((message, bad = false) => {
    setToast({ message, bad, id: Date.now() });
  }, []);
  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(t);
  }, [toast]);
  const refreshLevel = useCallback(() => get("/api/adaptation/").then((d) => setLevel(d.state)).catch(() => {}), []);
  useEffect(() => { refreshLevel(); }, [refreshLevel, parts.join("/")]);

  const section = parts[0] || "editor";
  let page;
  if (section === "topic") page = <TopicPage id={parts[1]} say={say} />;
  else if (section === "play" && parts[1]) page = <AttemptPage id={parts[1]} say={say} onLevel={setLevel} />;
  else if (section === "play") page = <PlayPage say={say} />;
  else if (section === "adaptation") page = <AdaptationPage say={say} onChange={refreshLevel} />;
  else page = <TopicsPage say={say} />;

  const nav = [["", "Editor", ["editor", "topic"]], ["play", "Play", ["play"]], ["adaptation", "Adaptation", ["adaptation"]]];
  return (
    <div className="shell">
      <aside className="side">
        <a className="brand" href="#/"><span className="dots" aria-hidden="true"><i /><i /><i /><i /></span>Quiz Factory</a>
        <nav>
          {nav.map(([href, label, keys]) => (
            <a key={label} href={`#/${href}`} className={keys.includes(section) ? "on" : ""}>{label}</a>
          ))}
        </nav>
        {level && (
          <div className="side-level">
            <span>Your level</span>
            <LevelTrack level={level.level} min={level.min} max={level.max} />
          </div>
        )}
        <a className="classic" href="/classic/">Classic interface</a>
      </aside>
      <main className="main">{page}</main>
      {toast && <div key={toast.id} className={`toast ${toast.bad ? "bad" : ""}`} role="status">{toast.message}</div>}
    </div>
  );
}

function Loading({ error, retry }) {
  if (error) return <div className="notice bad">{error}. <button className="btn ghost" onClick={retry}>Try again</button></div>;
  return <div className="loading" aria-busy="true">Loading…</div>;
}

function Busy({ run, children, className = "btn", busy = "Working…", disabled }) {
  const [on, setOn] = useState(false);
  return (
    <button className={className} disabled={on || disabled} onClick={async () => { setOn(true); try { await run(); } finally { setOn(false); } }}>
      {on ? busy : children}
    </button>
  );
}

/* ---------- Editor: topics ---------- */
function TopicsPage({ say }) {
  const { data, error, reload } = useAsync(() => get("/api/topics/"), []);
  const discover = async (mode) => {
    const r = await post(`/api/topics/discover/${mode}/`);
    say(r.message, !r.ok);
    reload();
  };
  if (!data) return <Loading error={error} retry={reload} />;
  return (
    <>
      <header className="page-head">
        <div><h1>Topics</h1><p>Most-viewed Wikipedia articles. Open one to load its text, build quizzes and fix the questions.</p></div>
        <div className="row">
          <Busy run={() => discover("live")} busy="Fetching from Wikipedia…">Fetch trending from Wikipedia</Busy>
          <Busy run={() => discover("sample")} className="btn ghost" busy="Loading…">Load sample data (offline)</Busy>
        </div>
      </header>
      {!data.topics.length && <div className="empty"><h2>No topics yet</h2><p>Fetch the trending list above, or load the sample set if you are offline.</p></div>}
      <div className="topic-grid">
        {data.topics.map((t) => (
          <a key={t.id} className="topic" href={`#/topic/${t.id}`}>
            <div className="topic-img" style={t.image ? { backgroundImage: `url(${t.image})` } : undefined}>
              {t.rank != null && <span className="rank">{t.rank}</span>}
            </div>
            <div className="topic-body">
              <h2>{t.title}</h2>
              <p className="muted clamp">{t.description || "Materials not loaded yet."}</p>
              {t.views != null && (<>
                <div className="bar"><i style={{ width: `${t.pop}%` }} /></div>
                <p className="muted small">{fmt(t.views)} views{t.sample ? " (sample figures)" : ""}</p>
              </>)}
              <p className="stages">
                <span><Dot status={t.materials} />Text</span><span><Dot status={t.media} />Media</span><span><Dot status={t.generation} />Quizzes</span>
              </p>
            </div>
          </a>
        ))}
      </div>
    </>
  );
}

/* ---------- Editor: one topic ---------- */
function TopicPage({ id, say }) {
  const { data, error, reload } = useAsync(() => get(`/api/topics/${id}/`), [id]);
  const [tab, setTab] = useState(0);
  const act = async (url) => { const r = await post(url); say(r.message, !r.ok); reload(); };
  if (!data) return <Loading error={error} retry={reload} />;
  const { topic: t, quizzes } = data;
  const failed = Object.entries(t.errors || {});
  const quiz = quizzes[Math.min(tab, quizzes.length - 1)];
  return (
    <>
      <a className="back" href="#/">All topics</a>
      <h1>{t.title}</h1>
      <div className="two">
        <aside className="panel source">
          {t.image && <img className="hero" src={t.image} alt="" />}
          <h2>Pipeline</h2>
          <ol className="steps">
            <li><Dot status={t.materials} /> Article text <em>{STAGES[t.materials]}</em></li>
            <li><Dot status={t.mediaStatus} /> Pictures <em>{STAGES[t.mediaStatus]}</em></li>
            <li><Dot status={t.generation} /> Quizzes <em>{STAGES[t.generation]}</em></li>
          </ol>
          {failed.map(([stage, msg]) => (
            <div className="notice bad" key={stage}>
              <b>{stage} failed.</b> {msg}
              <div className="row"><Busy className="btn small" run={() => act(stage === "materials" ? `/api/topics/${id}/materials/` : stage === "media" ? `/api/topics/${id}/media/` : `/api/topics/${id}/generate/`)}>Retry {stage}</Busy></div>
            </div>
          ))}
          {t.materials === "pending" && <Busy run={() => act(`/api/topics/${id}/materials/`)} busy="Loading from Wikipedia…">Load materials</Busy>}
          {t.materials === "ok" && (<>
            <h2>Why is it popular?</h2>
            <p>{t.why}</p>
            <p className="muted small"><a href={t.pageUrl} target="_blank" rel="noopener noreferrer">Open the Wikipedia article</a>{t.sample ? " (sample copy of the text)" : ""}</p>
            {t.media.length > 0 && (<>
              <h2>Pictures</h2>
              <div className="gallery">{t.media.map((m, i) => <figure key={i}><img src={m.url} alt="" /><figcaption>{m.caption}</figcaption></figure>)}</div>
            </>)}
            <details><summary>Article text used for questions</summary><p className="extract">{t.extract}</p></details>
          </>)}
        </aside>

        <section>
          {t.materials === "ok" && (
            <div className="panel">
              <div className="row between">
                <div><h2>Quizzes</h2><p className="muted small">Every question is built from one sentence of the article. The sentence and its link are shown under the question.</p></div>
                <Busy run={() => act(`/api/topics/${id}/generate/`)} busy="Generating…">{quizzes.length ? "Fill missing / regenerate untouched" : "Generate 5 quizzes"}</Busy>
              </div>
            </div>
          )}
          {quizzes.length > 0 && (
            <>
              <div className="tabs" role="tablist">
                {quizzes.map((q, i) => (
                  <button key={q.id} role="tab" aria-selected={i === tab} className={i === tab ? "on" : ""} onClick={() => setTab(i)}>
                    {q.title.split(":")[0]} <span className={`pill ${q.state}`}>{q.state}</span>
                  </button>
                ))}
              </div>
              <QuizEditor key={quiz.id} quiz={quiz} topic={t} say={say} reload={reload} act={act} />
            </>
          )}
          {t.materials === "ok" && !quizzes.length && <div className="empty"><h2>No quizzes yet</h2><p>Press “Generate 5 quizzes” to build them from the article.</p></div>}
        </section>
      </div>
    </>
  );
}

function QuizEditor({ quiz, topic, say, reload, act }) {
  return (
    <div className="panel">
      <div className="row between">
        <h2>{quiz.title}</h2>
        <Busy className="btn ghost" run={() => act(`/api/quizzes/${quiz.id}/ready/`)}>Mark all ready</Busy>
      </div>
      {quiz.note && (
        <div className="notice bad">{quiz.note}
          {quiz.kind === "picture" && topic.mediaStatus === "failed" && <Busy className="btn small" run={() => act(`/api/topics/${topic.id}/media/`)}>Retry media</Busy>}
        </div>
      )}
      {quiz.questions.map((q, i) => <QuestionRow key={q.id} q={q} i={i} say={say} reload={reload} />)}
    </div>
  );
}

function QuestionRow({ q, i, say, reload }) {
  const [edit, setEdit] = useState(false);
  const [form, setForm] = useState(null);
  const start = () => { setForm({ text: q.text, explanation: q.explanation, options: [...q.options], correct: q.correct, ready: q.status === "ready" }); setEdit(true); };
  const save = async () => {
    const r = await post(`/api/questions/${q.id}/`, { text: form.text, explanation: form.explanation, options: form.options, correct: form.correct, status: form.ready ? "ready" : "draft" });
    say(r.message, !r.ok); setEdit(false); reload();
  };
  const diff = async (dir) => { const r = await post(`/api/questions/${q.id}/difficulty/${dir}/`); say(r.message, !r.ok); reload(); };
  return (
    <article className="q">
      <div className="q-head">
        <span className={`pill ${q.status}`}>{q.status}</span>
        <span className="muted small">Difficulty {q.difficulty}{q.edited ? " · edited" : ""}</span>
        <span className="spacer" />
        <button className="btn small ghost" onClick={() => diff("easy")} title="Make this question easier">Too easy</button>
        <button className="btn small ghost" onClick={() => diff("hard")} title="Make this question harder">Too hard</button>
        {!edit && <button className="btn small" onClick={start}>Edit</button>}
      </div>
      {!edit ? (
        <>
          <p className="q-text">{q.text}</p>
          {q.image && <img className="thumb" src={q.image} alt="" />}
          {q.optionType === "image"
            ? <p className="muted small">Picture options. Correct: option {q.correct + 1}.</p>
            : <ul className="chips">{q.options.map((o, k) => <li key={k} className={k === q.correct ? "right" : ""}>{o}</li>)}</ul>}
          <p className="muted small source">Source: <a href={q.sourceUrl} target="_blank" rel="noopener noreferrer">article</a> — “{q.sourceQuote.length > 150 ? `${q.sourceQuote.slice(0, 150)}…` : q.sourceQuote}”</p>
        </>
      ) : (
        <div className="form">
          <label>Question<textarea rows="3" value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} /></label>
          {q.optionType === "text" && (
            <fieldset><legend>Options (select the correct one)</legend>
              {form.options.map((o, k) => (
                <div className="opt-edit" key={k}>
                  <input type="radio" name={`c${q.id}`} checked={form.correct === k} onChange={() => setForm({ ...form, correct: k })} aria-label={`Option ${k + 1} is correct`} />
                  <input type="text" value={o} onChange={(e) => { const options = [...form.options]; options[k] = e.target.value; setForm({ ...form, options }); }} />
                </div>
              ))}
            </fieldset>
          )}
          <label>Explanation<textarea rows="2" value={form.explanation} onChange={(e) => setForm({ ...form, explanation: e.target.value })} /></label>
          <label className="check"><input type="checkbox" checked={form.ready} onChange={(e) => setForm({ ...form, ready: e.target.checked })} /> Ready to play</label>
          <div className="row"><button className="btn" onClick={save}>Save question</button><button className="btn ghost" onClick={() => setEdit(false)}>Cancel</button></div>
        </div>
      )}
    </article>
  );
}

/* ---------- Play: choose a quiz ---------- */
function PlayPage({ say }) {
  const { data, error, reload } = useAsync(() => get("/api/play/"), []);
  if (!data) return <Loading error={error} retry={reload} />;
  const start = async (id) => {
    const r = await post(`/api/play/${id}/start/`);
    if (r.ok) go(`/play/${r.attempt}`); else say(r.message, true);
  };
  return (
    <>
      <header className="page-head"><div><h1>Play</h1><p>Only questions the editor marked ready are served. Each round has up to five questions and adapts to your answers.</p></div></header>
      {!data.quizzes.length && <div className="empty"><h2>Nothing to play yet</h2><p>In the Editor, generate quizzes for a topic and press “Mark all ready”.</p><a className="btn" href="#/">Go to the editor</a></div>}
      <div className="topic-grid">
        {data.quizzes.map((q) => (
          <div className="topic" key={q.id}>
            <div className="topic-img short" style={q.image ? { backgroundImage: `url(${q.image})` } : undefined} />
            <div className="topic-body">
              <h2>{q.title}</h2>
              <p className="muted">{q.ready} ready {q.ready === 1 ? "question" : "questions"}</p>
              <Busy run={() => start(q.id)}>Start</Busy>
            </div>
          </div>
        ))}
      </div>
    </>
  );
}

/* ---------- Play: one attempt ---------- */
function AttemptPage({ id, say, onLevel }) {
  const { data, error, reload } = useAsync(() => get(`/api/attempt/${id}/`), [id]);
  const [pick, setPick] = useState(null);
  const [fb, setFb] = useState(null);
  const [rated, setRated] = useState(null);
  if (!data) return <Loading error={error} retry={reload} />;

  if (data.phase === "result") {
    return (
      <>
        <a className="back" href="#/play">All quizzes</a>
        <h1>Round finished</h1>
        <div className="two wide-left">
          <div className="panel score"><b>{data.score}</b><span>of {data.count} correct</span>
            <div className="row"><Busy run={async () => { const r = await post(`/api/play/${data.quizId}/start/`); if (r.ok) { setPick(null); setFb(null); setRated(null); go(`/play/${r.attempt}`); } }}>Play again</Busy><a className="btn ghost" href="#/play">Other quizzes</a><a className="btn ghost" href="#/adaptation">See what changed</a></div>
          </div>
          <div className="panel">
            <h2>Your answers</h2>
            {data.answers.map((a) => (
              <p className="ans" key={a.id}><span className={`mark ${a.correct ? "yes" : "no"}`} role="img" aria-label={a.correct ? "Correct" : "Wrong"} />{a.text.length > 140 ? `${a.text.slice(0, 140)}…` : a.text}
                {" "}<a href={a.sourceUrl} target="_blank" rel="noopener noreferrer">source</a></p>
            ))}
          </div>
        </div>
      </>
    );
  }

  const q = data.question;
  const submit = async () => {
    const r = await post(`/api/attempt/${id}/answer/`, { question: q.id, choice: pick });
    if (!r.ok) { say(r.message, true); return; }
    setFb(r); onLevel(r.state);
  };
  const next = () => { setPick(null); setFb(null); setRated(null); reload(); };
  const rate = async (dir) => { const r = await post(`/api/attempt/${id}/feedback/${dir}/`); onLevel(r.state); setRated(dir); say(`Noted: too ${dir}. Level is now ${r.state.level.toFixed(1)}.`); };
  const answered = !!fb;
  const cls = (i) => (answered ? (i === fb.correctIndex ? "right" : i === fb.chosen ? "wrong" : "") : pick === i ? "chosen" : "");
  return (
    <>
      <a className="back" href="#/play">All quizzes</a>
      <div className="two play">
        <section className="panel q-card">
          <p className="muted small">{data.quiz} · question {data.n} of {data.total} · difficulty {q.difficulty}</p>
          <h1 className="q-big">{q.text}</h1>
          {q.image && <img className="q-img" src={q.image} alt="Question" />}
          <div className={`options ${q.optionType === "image" ? "img" : ""}`} role="radiogroup" aria-label="Answers">
            {q.options.map((o, i) => (
              <label key={i} className={cls(i)}>
                <input type="radio" name="opt" disabled={answered} checked={pick === i} onChange={() => setPick(i)} />
                {q.optionType === "image" ? <img src={o} alt={`Option ${i + 1}`} /> : <span>{o}</span>}
              </label>
            ))}
          </div>
          {!answered && <button className="btn big" disabled={pick == null} onClick={submit}>Answer</button>}
        </section>

        <aside className="rail">
          <div className="panel">
            <h2>Your level</h2>
            <LevelTrack level={answered ? fb.levelAfter : data.state.level} from={answered ? fb.levelBefore : null} to={answered ? fb.levelAfter : null} min={data.state.min} max={data.state.max} />
            <div className="progress" aria-label={`${data.answered} of ${data.total} answered`}>
              {Array.from({ length: data.total }).map((_, i) => <i key={i} className={i < data.answered + (answered ? 1 : 0) ? "full" : ""} />)}
            </div>
          </div>
          {answered && (
            <div className="panel fb">
              <h2 className={`verdict ${fb.correct ? "yes" : "no"}`}>{fb.correct ? "Correct" : "Not quite"}</h2>
              {fb.explanation && <p>{fb.explanation}</p>}
              <p className="muted small"><a href={fb.sourceUrl} target="_blank" rel="noopener noreferrer">Read the source</a></p>
              <div className="adapt">
                <b>How the system adapted</b>
                <p>Level {fb.levelBefore.toFixed(1)} → <b>{fb.levelAfter.toFixed(1)}</b> ({fb.correct ? `correct: +${fb.state.stepUp}` : `wrong: −${fb.state.stepDown}`}).
                  {fb.hasNext ? ` Next question will have difficulty ${fb.nextDifficulty}.` : " That was the last question."}</p>
                <div className="row"><span className="muted small">It felt…</span>
                  <button className="btn small ghost" disabled={!!rated} onClick={() => rate("easy")}>too easy</button>
                  <button className="btn small ghost" disabled={!!rated} onClick={() => rate("hard")}>too hard</button></div>
              </div>
              <button className="btn big" onClick={next}>{fb.hasNext ? "Next question" : "See results"}</button>
            </div>
          )}
        </aside>
      </div>
    </>
  );
}

/* ---------- Adaptation ---------- */
function AdaptationPage({ say, onChange }) {
  const { data, error, reload } = useAsync(() => get("/api/adaptation/"), []);
  if (!data) return <Loading error={error} retry={reload} />;
  const { state: s, events, preview } = data;
  const reset = async () => { const r = await post("/api/adaptation/reset/"); say(r.message); reload(); onChange(); };
  return (
    <>
      <header className="page-head"><div><h1>Adaptation</h1><p>How the system changes itself. Question text and answers are never changed automatically.</p></div>
        <Busy className="btn danger" run={reset}>Reset adaptation</Busy></header>
      <div className="two">
        <div className="panel">
          <h2>Current level</h2>
          <LevelTrack level={s.level} min={s.min} max={s.max} />
          <p className="muted">The next question is the unanswered ready question whose difficulty is closest to the level. Target difficulty now: <b>{preview.target}</b>.</p>
          <p className="muted">Ready questions by difficulty: easy {preview.counts[1]}, medium {preview.counts[2]}, hard {preview.counts[3]}.</p>
        </div>
        <div className="panel">
          <h2>Parameters</h2>
          <dl className="params">
            <dt>Starting level</dt><dd>2.0 (range {s.min}–{s.max})</dd>
            <dt>Correct answer</dt><dd>+{s.stepUp}</dd>
            <dt>Wrong answer</dt><dd>−{s.stepDown}</dd>
            <dt>“Too easy / too hard” button</dt><dd>±{s.feedbackStep}</dd>
            <dt>Answers seen</dt><dd>{s.seen}</dd>
          </dl>
        </div>
      </div>
      <div className="panel">
        <h2>Change log</h2>
        {!events.length ? <p className="muted">No changes yet. Play a quiz and they will appear here.</p> : (
          <table><thead><tr><th>Time</th><th>Signal</th><th>Detail</th><th>Parameter</th><th>Before → after</th></tr></thead>
            <tbody>{events.map((e) => <tr key={e.id}><td>{e.time}</td><td>{e.signal}</td><td>{e.detail}</td><td>{e.param}</td><td>{e.before} → {e.after}</td></tr>)}</tbody></table>
        )}
      </div>
    </>
  );
}
