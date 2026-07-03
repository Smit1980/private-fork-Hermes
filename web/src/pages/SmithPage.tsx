import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  Brain,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  Clock3,
  FileText,
  Loader2,
  MessageSquare,
  PenLine,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Badge } from "@nous-research/ui/ui/components/badge";
import { Button } from "@nous-research/ui/ui/components/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@nous-research/ui/ui/components/card";
import { cn } from "@/lib/utils";
import { usePageHeader } from "@/contexts/usePageHeader";
import { fetchJSON } from "@/lib/api";

// ── Types ────────────────────────────────────────────────────────────────

type AgentId = "assistant" | "researcher" | "copywriter" | "secretary";

type Agent = {
  id: AgentId;
  name: string;
  role: string;
  summary: string;
  accent: string;
  status: string;
  icon: string;
  chips: string[];
  focus: string;
};

type SmithStatus = {
  orchestrator: { name: string; status: string; role: string };
  metrics: { label: string; value: string; hint: string }[];
  reminders: { title: string; when: string; agent: string }[];
  today_tasks: {
    time: string;
    title: string;
    tag: string;
    tone: "success" | "secondary" | "outline" | "warning";
  }[];
};

type Template = {
  title: string;
  text: string;
  agent: string;
  category?: string;
  skill?: string;
};

const ICON_MAP: Record<string, typeof Brain> = {
  Brain,
  Search,
  PenLine,
  FileText,
};

// ── Components ────────────────────────────────────────────────────────────

function AccentDot({ accent }: { accent: string }) {
  const color =
    accent === "emerald"
      ? "bg-emerald-300 shadow-[0_0_14px_rgba(52,211,153,0.9)]"
      : accent === "lime"
        ? "bg-lime-300 shadow-[0_0_14px_rgba(190,242,100,0.85)]"
        : accent === "teal"
          ? "bg-cyan-300 shadow-[0_0_14px_rgba(103,232,249,0.85)]"
          : "bg-slate-300 shadow-[0_0_14px_rgba(203,213,225,0.7)]";

  return <span className={cn("h-2.5 w-2.5 rounded-full", color)} />;
}

function AgentCard({
  agent,
  active,
  onSelect,
}: {
  agent: Agent;
  active: boolean;
  onSelect: (id: AgentId) => void;
}) {
  const Icon = ICON_MAP[agent.icon] ?? Brain;

  return (
    <button
      type="button"
      onClick={() => onSelect(agent.id)}
      aria-pressed={active}
      className={cn(
        "group flex min-w-[78vw] snap-start items-start gap-3 rounded-[1rem] border p-4 text-left transition-all",
        "relative overflow-hidden",
        "sm:min-w-[24rem] xl:min-w-0",
        active
          ? "border-emerald-300/80 bg-emerald-400/12 shadow-[0_0_0_1px_rgba(52,211,153,0.26),0_0_34px_rgba(16,185,129,0.26)]"
          : "border-emerald-900/80 bg-black/45 hover:border-emerald-300/55 hover:bg-emerald-950/45 hover:shadow-[0_0_22px_rgba(16,185,129,0.12)]",
      )}
    >
      <span className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-emerald-300/70 to-transparent" />
      <div
        className={cn(
          "flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border",
          active
            ? "border-emerald-300/70 bg-emerald-300/15 shadow-[0_0_22px_rgba(52,211,153,0.18)]"
            : "border-emerald-900/80 bg-black/40",
        )}
      >
        <Icon
          className={cn(
            "h-5 w-5",
            active ? "text-emerald-300" : "text-muted-foreground",
          )}
        />
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-foreground">
              {agent.name}
            </p>
            <p className="truncate text-xs text-text-secondary">
              {agent.role}
            </p>
          </div>
          <AccentDot accent={agent.accent} />
        </div>

        <p className="mt-2 line-clamp-2 text-sm leading-6 text-text-secondary">
          {agent.summary}
        </p>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {agent.chips.slice(0, 3).map((chip) => (
            <Badge key={chip} tone="outline" className="text-[11px]">
              {chip}
            </Badge>
          ))}
        </div>
      </div>
    </button>
  );
}

function TaskRow({
  time,
  title,
  tag,
  tone,
}: {
  time: string;
  title: string;
  tag: string;
  tone: "success" | "secondary" | "outline" | "warning";
}) {
  return (
    <div className="flex items-start gap-3 rounded-[1rem] border border-border/60 bg-background/30 p-3">
      <div className="flex w-14 shrink-0 flex-col items-center gap-1 rounded-2xl border border-border/60 bg-card/50 py-2 text-center">
        <Clock3 className="h-4 w-4 text-emerald-300" />
        <span className="text-xs font-semibold tabular-nums text-foreground">
          {time}
        </span>
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <p className="truncate text-sm font-medium text-foreground">
            {title}
          </p>
          <Badge tone={tone} className="shrink-0 text-[11px]">
            {tag}
          </Badge>
        </div>
        <p className="mt-1 text-xs text-text-secondary">
          Смарт-поручение готово к выполнению.
        </p>
      </div>
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────

export default function SmithPage() {
  const [activeAgentId, setActiveAgentId] = useState<AgentId>("assistant");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [status, setStatus] = useState<SmithStatus | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [delegateMsg, setDelegateMsg] = useState<string | null>(null);
  const [delegating, setDelegating] = useState(false);
  const { setTitle, setAfterTitle, setEnd } = usePageHeader();

  // ── Fetch data ──────────────────────────────────────────────────────

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [statusData, agentsData, templatesData] = await Promise.all([
          fetchJSON<SmithStatus>("/api/smith/status"),
          fetchJSON<{ agents: Agent[] }>("/api/smith/agents"),
          fetchJSON<{ templates: Template[] }>("/api/smith/templates"),
        ]);
        if (cancelled) return;
        setStatus(statusData);
        setAgents(agentsData.agents);
        setTemplates(templatesData.templates);
        setError(null);
      } catch (err: unknown) {
        if (cancelled) return;
        console.error("Smith API error:", err);
        setError(err instanceof Error ? err.message : "Не удалось загрузить данные");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  // ── Delegate action ─────────────────────────────────────────────────

  const handleTemplate = useCallback(
    async (template: Template) => {
      setDelegating(true);
      setDelegateMsg(null);
      try {
        const res = await fetchJSON<{ ok: boolean; message: string }>(
          "/api/smith/delegate",
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ agent: template.agent, prompt: template.text }),
          },
        );
        setDelegateMsg(res.message);
        setTimeout(() => setDelegateMsg(null), 6000);
      } catch (err: unknown) {
        setDelegateMsg(
          err instanceof Error ? err.message : "Ошибка делегирования",
        );
      } finally {
        setDelegating(false);
      }
    },
    [],
  );

  const handleQuickAction = useCallback(
    async (agentId: string, label: string) => {
      setDelegating(true);
      setDelegateMsg(null);
      try {
        const res = await fetchJSON<{ ok: boolean; message: string }>(
          "/api/smith/delegate",
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ agent: agentId, prompt: label }),
          },
        );
        setDelegateMsg(res.message);
        setTimeout(() => setDelegateMsg(null), 6000);
      } catch (err: unknown) {
        setDelegateMsg(
          err instanceof Error ? err.message : "Ошибка делегирования",
        );
      } finally {
        setDelegating(false);
      }
    },
    [],
  );

  const activeAgent = useMemo(
    () => agents.find((a) => a.id === activeAgentId) ?? agents[0] ?? null,
    [agents, activeAgentId],
  );

  // ── Page header ─────────────────────────────────────────────────────

  useEffect(() => {
    setTitle(status?.orchestrator?.name ?? "Смит");
    setAfterTitle(
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="success" className="gap-1.5">
          <Brain className="h-3.5 w-3.5" />
          {status?.orchestrator?.role ?? "ОРКЕСТРАТОР"}
        </Badge>
        <Badge tone="outline" className="gap-1.5">
          <ShieldCheck className="h-3.5 w-3.5" />
          Telegram · Web
        </Badge>
      </div>,
    );
    setEnd(
      <div className="hidden items-center gap-2 sm:flex">
        <Button ghost size="sm" className="gap-2">
          <Sparkles className="h-4 w-4" />
          Быстрый старт
        </Button>
        <Button size="sm" className="gap-2">
          <ArrowRight className="h-4 w-4" />
          Создать задачу
        </Button>
      </div>,
    );

    return () => {
      setTitle(null);
      setAfterTitle(null);
      setEnd(null);
    };
  }, [setAfterTitle, setEnd, setTitle, status]);

  // ── Loading / Error ─────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="flex flex-1 items-center justify-center gap-3 text-text-secondary">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        <span className="text-sm">Загрузка панели…</span>
      </div>
    );
  }

  if (error || !status || !activeAgent) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <Card className="border-border/60 bg-card/65 p-8 text-center">
          <p className="text-sm text-text-secondary">
            {error ?? "Данные не загружены"}
          </p>
          <Button
            className="mt-4"
            onClick={() => window.location.reload()}
          >
            Перезагрузить
          </Button>
        </Card>
      </div>
    );
  }

  const ActiveIcon = ICON_MAP[activeAgent.icon] ?? Brain;

  return (
    <div className="relative flex min-h-0 flex-1 overflow-hidden bg-[#020806] text-emerald-50">
      {/* Background grid + glow */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-100"
        style={{
          backgroundImage:
            "linear-gradient(rgba(52,211,153,0.15) 1px, transparent 1px), linear-gradient(90deg, rgba(52,211,153,0.15) 1px, transparent 1px)",
          backgroundSize: "26px 26px",
          maskImage:
            "linear-gradient(180deg, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.46) 38%, rgba(0,0,0,0.98) 100%)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-25 mix-blend-screen"
        style={{
          backgroundImage:
            "repeating-linear-gradient(90deg, transparent 0 18px, rgba(52,211,153,0.2) 19px, transparent 20px), repeating-linear-gradient(180deg, transparent 0 34px, rgba(52,211,153,0.18) 35px, transparent 36px)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-56 bg-[radial-gradient(circle_at_50%_0%,rgba(16,185,129,0.32),transparent_58%)]"
      />

      {/* Delegate toast */}
      {delegateMsg && (
        <div className="absolute left-1/2 top-4 z-50 -translate-x-1/2 rounded-[1rem] border border-emerald-300/70 bg-black/85 px-5 py-3 text-sm text-emerald-100 shadow-[0_0_34px_rgba(16,185,129,0.36)] backdrop-blur-xl">
          {delegateMsg}
        </div>
      )}

      <div className="relative mx-auto flex w-full max-w-7xl flex-1 flex-col gap-4 px-4 py-4 sm:px-6 lg:px-8 lg:py-6">
        {/* Top row: orchestrator + agent detail */}
        <section className="grid gap-4 xl:grid-cols-[minmax(320px,360px)_minmax(0,1fr)]">
          {/* Orchestrator panel */}
          <Card className="overflow-hidden border-emerald-400/25 bg-[#03120d]/88 shadow-[0_0_0_1px_rgba(52,211,153,0.08),0_24px_80px_rgba(0,0,0,0.45)] backdrop-blur-xl">
            <CardContent className="space-y-4 p-4 sm:p-5">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-emerald-300/70 bg-emerald-300/15 shadow-[0_0_28px_rgba(52,211,153,0.22)]">
                      <Brain className="h-5 w-5 text-emerald-300" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs uppercase tracking-[0.22em] text-emerald-300/90">
                        {status.orchestrator.role}
                      </p>
                      <h2 className="truncate text-2xl font-semibold text-foreground">
                        {status.orchestrator.name}
                      </h2>
                    </div>
                  </div>
                  <p className="mt-3 max-w-[32ch] text-sm leading-6 text-text-secondary">
                    Управляет задачами, распределяет работу по субагентам и
                    держит общий контекст чистым.
                  </p>
                </div>
                <Badge tone="success" className="shrink-0 gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {status.orchestrator.status}
                </Badge>
              </div>

              {/* Metrics */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {status.metrics.map((metric) => (
                  <div
                    key={metric.label}
                  className="rounded-[1rem] border border-emerald-900/80 bg-black/45 p-3 shadow-[inset_0_1px_0_rgba(52,211,153,0.12)]"
                  >
                    <p className="text-[11px] uppercase tracking-[0.18em] text-text-tertiary">
                      {metric.label}
                    </p>
                    <div className="mt-2 flex items-end justify-between gap-2">
                      <span className="text-lg font-semibold text-foreground">
                        {metric.value}
                      </span>
                      <span className="text-xs text-text-secondary">
                        {metric.hint}
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              {/* Agent roster */}
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-300" />
                  <p className="text-xs uppercase tracking-[0.2em] text-text-tertiary">
                    Агенты
                  </p>
                </div>
                <div className="flex gap-3 overflow-x-auto pb-1 xl:flex-col xl:overflow-visible">
                  {agents.map((agent) => (
                    <AgentCard
                      key={agent.id}
                      agent={agent}
                      active={agent.id === activeAgentId}
                      onSelect={setActiveAgentId}
                    />
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Active agent detail */}
          <Card className="overflow-hidden border-emerald-300/45 bg-[#03120d]/92 shadow-[0_0_0_1px_rgba(52,211,153,0.14),0_0_60px_rgba(16,185,129,0.13)] backdrop-blur-xl">
            <CardContent className="flex h-full min-h-[30rem] flex-col p-4 sm:p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Badge tone="secondary" className="gap-1.5">
                      <ActiveIcon className="h-3.5 w-3.5" />
                      {activeAgent.role}
                    </Badge>
                    <Badge tone="outline" className="gap-1.5">
                      {activeAgent.status}
                    </Badge>
                  </div>
                  <h3 className="mt-3 text-3xl font-semibold tracking-tight text-foreground">
                    {activeAgent.name}
                  </h3>
                  <p className="mt-2 max-w-2xl text-base leading-7 text-text-secondary">
                    {activeAgent.summary}
                  </p>
                </div>

                <div className="rounded-[1.1rem] border border-emerald-400/25 bg-black/45 p-3">
                  <p className="text-[11px] uppercase tracking-[0.18em] text-text-tertiary">
                    Следующий фокус
                  </p>
                  <p className="mt-2 max-w-[18ch] text-sm leading-6 text-foreground">
                    {activeAgent.focus}
                  </p>
                </div>
              </div>

              <div className="mt-5 flex flex-wrap gap-2">
                {activeAgent.chips.map((chip) => (
                  <Badge key={chip} tone="outline" className="gap-1.5 text-xs">
                    <ChevronRight className="h-3 w-3" />
                    {chip}
                  </Badge>
                ))}
              </div>

              <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
                <div className="rounded-[1.2rem] border border-emerald-300/45 bg-emerald-400/10 p-4 shadow-[inset_0_0_28px_rgba(16,185,129,0.08)]">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-xs uppercase tracking-[0.2em] text-emerald-300/85">
                      Текущий ответ
                    </p>
                    <Badge tone="success" className="gap-1.5">
                      <MessageSquare className="h-3.5 w-3.5" />
                      live
                    </Badge>
                  </div>
                  <div className="mt-3 space-y-3 text-sm leading-6 text-text-secondary">
                    <p>
                      Смит принял задачу, выбрал профильного субагента и
                      готовит результат без лишнего шума в контексте.
                    </p>
                    <div className="rounded-[1rem] border border-emerald-400/25 bg-black/55 p-3 font-mono-ui text-xs leading-6 text-emerald-50 shadow-[inset_0_0_24px_rgba(0,0,0,0.4)]">
                      <p className="text-emerald-300/90">
                        [{activeAgent.name}]
                      </p>
                      <p>1. Понял задачу</p>
                      <p>2. Отдал подзадачу нужному агенту</p>
                      <p>3. Свернул результат в короткий итог</p>
                    </div>
                  </div>
                </div>

                {/* Quick actions */}
                <div className="rounded-[1.2rem] border border-emerald-400/25 bg-black/45 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-xs uppercase tracking-[0.2em] text-text-tertiary">
                      Быстрые действия
                    </p>
                    <Plus className="h-4 w-4 text-emerald-300" />
                  </div>
                  <div className="mt-3 grid gap-2">
                    <Button
                      ghost
                      className="min-h-[44px] justify-start gap-2 border border-emerald-900/70 bg-emerald-950/25 hover:border-emerald-300/60 hover:bg-emerald-400/12"
                      disabled={delegating}
                      onClick={() =>
                        handleQuickAction("assistant", "Запросить оркестрацию")
                      }
                    >
                      <Brain className="h-4 w-4" />
                      Запросить оркестрацию
                    </Button>
                    <Button
                      ghost
                      className="min-h-[44px] justify-start gap-2 border border-emerald-900/70 bg-emerald-950/25 hover:border-emerald-300/60 hover:bg-emerald-400/12"
                      disabled={delegating}
                      onClick={() =>
                        handleQuickAction(
                          "researcher",
                          "Отправить в исследование",
                        )
                      }
                    >
                      <Search className="h-4 w-4" />
                      Отправить в исследование
                    </Button>
                    <Button
                      ghost
                      className="min-h-[44px] justify-start gap-2 border border-emerald-900/70 bg-emerald-950/25 hover:border-emerald-300/60 hover:bg-emerald-400/12"
                      disabled={delegating}
                      onClick={() =>
                        handleQuickAction("copywriter", "Сформировать текст")
                      }
                    >
                      <PenLine className="h-4 w-4" />
                      Сформировать текст
                    </Button>
                    <Button
                      ghost
                      className="min-h-[44px] justify-start gap-2 border border-emerald-900/70 bg-emerald-950/25 hover:border-emerald-300/60 hover:bg-emerald-400/12"
                      disabled={delegating}
                      onClick={() =>
                        handleQuickAction("secretary", "Создать протокол")
                      }
                    >
                      <FileText className="h-4 w-4" />
                      Создать протокол
                    </Button>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Bottom row: templates + planner */}
        <section className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]">
          {/* Templates */}
          <Card className="overflow-hidden border-emerald-400/25 bg-[#03120d]/88 shadow-[0_0_0_1px_rgba(52,211,153,0.08),0_24px_80px_rgba(0,0,0,0.42)] backdrop-blur-xl">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <Sparkles className="h-4 w-4 text-emerald-300" />
                Шаблоны
              </CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2">
              {templates.map((template) => (
                <button
                  key={template.title}
                  type="button"
                  disabled={delegating}
                  className="group relative overflow-hidden rounded-[1rem] border border-emerald-900/80 bg-black/45 p-4 text-left transition-colors hover:border-emerald-300/60 hover:bg-emerald-950/45 hover:shadow-[0_0_28px_rgba(16,185,129,0.16)] disabled:opacity-50"
                  onClick={() => handleTemplate(template)}
                >
                  <span className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-emerald-300/70 to-transparent opacity-0 transition-opacity group-hover:opacity-100" />
                  <div className="mb-3 flex flex-wrap gap-1.5">
                    {template.category && (
                      <Badge tone="secondary" className="text-[11px]">
                        {template.category}
                      </Badge>
                    )}
                    {template.skill && (
                      <Badge tone="outline" className="text-[11px]">
                        /{template.skill}
                      </Badge>
                    )}
                  </div>
                  <p className="text-sm font-semibold text-foreground">
                    {template.title}
                  </p>
                  <p className="mt-2 text-sm leading-6 text-text-secondary">
                    {template.text}
                  </p>
                  <div className="mt-3 inline-flex items-center gap-1 text-xs text-emerald-300">
                    Запустить
                    <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                  </div>
                </button>
              ))}
            </CardContent>
          </Card>

          {/* Daily planner + reminders */}
          <Card className="overflow-hidden border-emerald-300/35 bg-[#03120d]/92 shadow-[0_0_0_1px_rgba(52,211,153,0.1),0_0_60px_rgba(16,185,129,0.1)] backdrop-blur-xl">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <CalendarDays className="h-4 w-4 text-emerald-300" />
                Ежедневник
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {status.today_tasks.map((task) => (
                <TaskRow
                  key={`${task.time}-${task.title}`}
                  time={task.time}
                  title={task.title}
                  tag={task.tag}
                  tone={task.tone}
                />
              ))}

              {status.reminders.length > 0 && (
                <div className="mt-4 rounded-[1rem] border border-dashed border-emerald-300/50 bg-emerald-400/10 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs uppercase tracking-[0.2em] text-emerald-300/85">
                      Напоминания
                    </p>
                    <Clock3 className="h-4 w-4 text-emerald-300" />
                  </div>
                  <div className="mt-3 space-y-2">
                    {status.reminders.map((item) => (
                      <div
                        key={item.title}
                        className="flex items-center justify-between gap-3 rounded-2xl border border-border/60 bg-background/30 px-3 py-2"
                      >
                        <span className="text-sm text-foreground">
                          {item.title}
                        </span>
                        <span className="text-xs text-text-secondary">
                          {item.when}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </section>
      </div>
    </div>
  );
}
