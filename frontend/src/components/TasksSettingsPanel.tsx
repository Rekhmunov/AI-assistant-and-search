import { useCallback, useEffect, useState } from "react";
import { useAuthStore } from "../store/authStore";
import { useTouchThread } from "../hooks/useTouchThread";

const API_BASE = import.meta.env.VITE_API_URL || "";

type TaskGroup = { chat_id: number; title: string };

type TaskItem = {
  id: string;
  name: string;
  instruction: string;
  rules: string;
  columns: string;
  result_columns: string[];
  max_chat_id: number | null;
  max_chat_ids: number[];
  group_title: string;
  schedule: string;
  time: string;
  weekday: string;
  enabled: boolean;
  pending: number;
  row_count: number;
  rows: Record<string, unknown>[];
  last_error: string;
};

type FormState = {
  name: string;
  instruction: string;
  rules: string;
  columns: string;
  chat_ids: string[];
  group_titles: Record<string, string>;
  schedule: string;
  time: string;
  weekday: string;
};

const WEEKDAYS = [
  { key: "mon", label: "Понедельник" },
  { key: "tue", label: "Вторник" },
  { key: "wed", label: "Среда" },
  { key: "thu", label: "Четверг" },
  { key: "fri", label: "Пятница" },
  { key: "sat", label: "Суббота" },
  { key: "sun", label: "Воскресенье" },
];

const emptyForm = (): FormState => ({
  name: "",
  instruction: "",
  rules: "",
  columns: "",
  chat_ids: [],
  group_titles: {},
  schedule: "manual",
  time: "18:00",
  weekday: "fri",
});

export function TasksSettingsPanel({ threadId }: { threadId: string }) {
  const token = useAuthStore((s) => s.token);
  const touchThread = useTouchThread(threadId, token);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState("");

  const headers = {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/agent/threads/${threadId}/tasks`, { headers });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setTasks(data.tasks || []);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось загрузить поручения");
    } finally {
      setLoading(false);
    }
  }, [threadId, token]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (form: FormState) => {
    setSaving(true);
    setError("");
    try {
      const body = {
        name: form.name.trim(),
        instruction: form.instruction.trim(),
        rules: form.rules.trim(),
        columns: form.columns.trim(),
        groups: form.chat_ids.map((chatId) => ({
          chat_id: Number(chatId),
          title: form.group_titles[chatId] || "Группа MAX",
        })),
        schedule: form.schedule,
        time: form.time,
        weekday: form.weekday,
      };
      const url = editingId
        ? `${API_BASE}/api/agent/threads/${threadId}/tasks/${editingId}`
        : `${API_BASE}/api/agent/threads/${threadId}/tasks`;
      const res = await fetch(url, {
        method: editingId ? "PATCH" : "POST",
        headers,
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(await res.text());
      setShowForm(false);
      setEditingId(null);
      void touchThread();
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось сохранить поручение");
    } finally {
      setSaving(false);
    }
  };

  const collect = async (id: string) => {
    setBusyId(id);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/agent/threads/${threadId}/tasks/${id}/collect`, {
        method: "POST",
        headers,
      });
      if (!res.ok) throw new Error(await res.text());
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось собрать таблицу");
    } finally {
      setBusyId("");
    }
  };

  const download = async (id: string) => {
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/agent/threads/${threadId}/tasks/${id}/xlsx`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "poruchenie.xlsx";
      link.click();
      URL.revokeObjectURL(url);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось скачать таблицу");
    }
  };

  const remove = async (id: string) => {
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/agent/threads/${threadId}/tasks/${id}`, {
        method: "DELETE",
        headers,
      });
      if (!res.ok) throw new Error(await res.text());
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Не удалось удалить поручение");
    }
  };

  const editing = editingId ? tasks.find((item) => item.id === editingId) : undefined;

  return (
    <div className="rm-panel">
      <div className="rm-panel-header">
        <h3 className="rm-panel-title">Поручения</h3>
        {!showForm && (
          <button
            className="rm-btn rm-btn--primary"
            onClick={() => {
              setEditingId(null);
              setShowForm(true);
              setError("");
            }}
          >
            + Добавить
          </button>
        )}
      </div>

      {error && <div className="rm-error">{error}</div>}

      {showForm && (
        <TaskForm
          threadId={threadId}
          token={token}
          initial={
            editing
              ? {
                  name: editing.name,
                  instruction: editing.instruction,
                  rules: editing.rules || "",
                  columns: editing.columns,
                  chat_ids: (editing.max_chat_ids?.length ? editing.max_chat_ids : editing.max_chat_id != null ? [editing.max_chat_id] : []).map(String),
                  group_titles: Object.fromEntries(
                    (editing.max_chat_ids?.length ? editing.max_chat_ids : editing.max_chat_id != null ? [editing.max_chat_id] : []).map((chatId) => [
                      String(chatId),
                      editing.group_title,
                    ]),
                  ),
                  schedule: editing.schedule,
                  time: editing.time,
                  weekday: editing.weekday,
                }
              : undefined
          }
          saving={saving}
          onCancel={() => {
            setShowForm(false);
            setEditingId(null);
          }}
          onSave={save}
        />
      )}

      {loading ? (
        <div className="rm-loading">Загрузка...</div>
      ) : tasks.length === 0 && !showForm ? (
        <div className="rm-empty">
          <div className="rm-empty-text">Поручений пока нет</div>
          <div className="rm-empty-hint">
            Добавьте бота в группу, сделайте его администратором и опишите, какие данные забирать из сообщений и картинок.
          </div>
        </div>
      ) : (
        <div className="rm-list">
          {tasks.map((task) => (
            <div className="rm-card" key={task.id}>
              <div className="rm-card-text">{task.name || "Поручение"}</div>
              <div className="rm-card-schedule">{task.instruction}</div>
              <div className="rm-card-meta">
                <span className="rm-tag">{task.group_title || "Группа"}</span>
                <span className="rm-card-next">
                  Новых сообщений: {task.pending}. Строк: {task.row_count}.
                </span>
              </div>
              {task.last_error && <div className="rm-error">{task.last_error}</div>}
              {task.rows.length > 0 && (
                <div className="task-table-wrap">
                  <table className="task-table">
                    <thead>
                      <tr>
                        {(task.result_columns.length ? task.result_columns : Object.keys(task.rows[0]).filter((key) => !key.startsWith("_"))).map((col) => (
                          <th key={col}>{col}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {task.rows.map((row, index) => (
                        <tr key={String(row._id || index)}>
                          {(task.result_columns.length ? task.result_columns : Object.keys(row).filter((key) => !key.startsWith("_"))).map((col) => (
                            <td key={col}>{String(row[col] ?? "")}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="rm-card-actions">
                <button className="rm-btn rm-btn--primary rm-btn--sm" disabled={busyId === task.id} onClick={() => void collect(task.id)}>
                  {busyId === task.id ? "Собираем..." : "Собрать таблицу"}
                </button>
                <button className="rm-btn rm-btn--ghost rm-btn--sm" onClick={() => void download(task.id)}>
                  Скачать Excel
                </button>
                <button
                  className="rm-btn rm-btn--ghost rm-btn--sm"
                  onClick={() => {
                    setEditingId(task.id);
                    setShowForm(true);
                  }}
                >
                  Изменить
                </button>
                <button className="rm-btn rm-btn--ghost rm-btn--sm" onClick={() => void remove(task.id)}>
                  Удалить
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function TaskForm({
  threadId,
  token,
  initial,
  saving,
  onCancel,
  onSave,
}: {
  threadId: string;
  token: string | null;
  initial?: Partial<FormState>;
  saving: boolean;
  onCancel: () => void;
  onSave: (form: FormState) => void;
}) {
  const [form, setForm] = useState<FormState>({ ...emptyForm(), ...(initial || {}) });
  const [groups, setGroups] = useState<TaskGroup[]>([]);
  const [hint, setHint] = useState("");
  const patch = (next: Partial<FormState>) => setForm((current) => ({ ...current, ...next }));

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    fetch(`${API_BASE}/api/agent/threads/${threadId}/task-groups`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (res) => {
        if (!res.ok) throw new Error("Не удалось получить список групп");
        return res.json();
      })
      .then((data: { groups?: TaskGroup[]; hint?: string }) => {
        if (cancelled) return;
        setGroups(Array.isArray(data.groups) ? data.groups : []);
        setHint(data.hint || "");
      })
      .catch(() => {
        if (!cancelled) setHint("Не удалось проверить группы. Попробуйте ещё раз.");
      });
    return () => {
      cancelled = true;
    };
  }, [threadId, token]);

  const canSave = form.instruction.trim().length > 0 && form.chat_ids.length > 0;

  return (
    <div className="rm-form-card">
      <div className="rm-field">
        <label className="rm-label">Название</label>
        <input className="rm-input" value={form.name} onChange={(e) => patch({ name: e.target.value })} placeholder="Например: Остатки на складе" />
      </div>
      <div className="rm-field">
        <label className="rm-label">Группы MAX</label>
        {groups.length > 0 ? (
          <div className="rm-radio-group">
            {groups.map((group) => {
              const chatId = String(group.chat_id);
              const checked = form.chat_ids.includes(chatId);
              return (
                <label className="rm-radio" key={group.chat_id}>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => {
                      const chat_ids = checked ? form.chat_ids.filter((id) => id !== chatId) : [...form.chat_ids, chatId];
                      patch({ chat_ids, group_titles: { ...form.group_titles, [chatId]: group.title } });
                    }}
                  />
                  {group.title}
                </label>
              );
            })}
          </div>
        ) : (
          <div className="rm-empty-hint">{hint || "Проверяем группы, где вы и бот администраторы…"}</div>
        )}
      </div>
      <div className="rm-field">
        <label className="rm-label">Что собрать</label>
        <textarea
          className="rm-textarea"
          rows={3}
          value={form.instruction}
          onChange={(e) => patch({ instruction: e.target.value })}
          placeholder="Например: со всех выбранных групп собери остатки в одну таблицу."
        />
      </div>
      <div className="rm-field">
        <label className="rm-label">Как читать и что записывать</label>
        <textarea
          className="rm-textarea"
          rows={4}
          value={form.rules}
          onChange={(e) => patch({ rules: e.target.value })}
          placeholder="Например: на фото бывают белая и бежевая микрофибра и разные юрлица. Каждую позицию пиши отдельной строкой: юрлицо, товар, цвет, количество. Если группа пишет текстом, бери те же поля из текста."
        />
      </div>
      <div className="rm-field">
        <label className="rm-label">Колонки таблицы</label>
        <input
          className="rm-input"
          value={form.columns}
          onChange={(e) => patch({ columns: e.target.value })}
          placeholder="Юрлицо, товар, цвет, количество"
        />
      </div>
      <div className="rm-field">
        <label className="rm-label">Когда собирать</label>
        <select className="rm-select" value={form.schedule} onChange={(e) => patch({ schedule: e.target.value })}>
          <option value="manual">Только по кнопке</option>
          <option value="daily">Каждый день</option>
          <option value="weekly">Раз в неделю</option>
        </select>
      </div>
      {form.schedule !== "manual" && (
        <div className="rm-field-row">
          {form.schedule === "weekly" && (
            <select className="rm-select" value={form.weekday} onChange={(e) => patch({ weekday: e.target.value })}>
              {WEEKDAYS.map((day) => (
                <option key={day.key} value={day.key}>
                  {day.label}
                </option>
              ))}
            </select>
          )}
          <input className="rm-input" type="time" step={60} value={form.time} onChange={(e) => patch({ time: e.target.value })} />
        </div>
      )}
      <div className="rm-form-actions">
        <button className="rm-btn rm-btn--primary" disabled={!canSave || saving} onClick={() => onSave(form)}>
          {saving ? "Сохраняем..." : "Сохранить"}
        </button>
        <button className="rm-btn rm-btn--ghost" onClick={onCancel}>
          Отмена
        </button>
      </div>
    </div>
  );
}
