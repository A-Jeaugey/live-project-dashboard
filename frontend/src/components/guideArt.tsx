import { useState, type CSSProperties, type ReactNode } from "react";
import type { ColumnKey } from "../lib/types";
import { COLUMN_NAMES } from "../lib/voice";
import { Agent, Domain } from "./bits";
import { ColumnGlyph } from "./cards";

/*
 * Illustrations du mode d'emploi. Elles sont dessinées avec les classes de la vraie interface (fiches, pastilles,
 * boutons) : si l'apparence change, les illustrations suivent. Elles sont inertes : rien n'y est cliquable.
 */

/** Une illustration et sa légende. */
export function Figure({ caption, children, className = "" }: { caption: ReactNode; children: ReactNode; className?: string }) {
  return (
    <figure className={`m-0 ${className}`}>
      <div className="specimen">{children}</div>
      <figcaption className="mt-2 text-[12px] leading-snug text-faint">{caption}</figcaption>
    </figure>
  );
}

/** Une fiche du tableau, telle qu'elle apparaît dans sa colonne. */
export function SpecimenCard({
  column,
  iid,
  title,
  domain,
  people = [],
  take = false,
  children,
}: {
  column: ColumnKey;
  iid: number;
  title: string;
  domain?: string;
  people?: string[];
  /** Montre le bouton « Je prends ». */
  take?: boolean;
  /** Pastilles de signal sous la fiche (état de la merge request, par exemple). */
  children?: ReactNode;
}) {
  const done = column === "done";
  return (
    <div className="card" data-kind={column}>
      <span className="flex items-start justify-between gap-3">
        <span className="min-w-0">
          <span className="ref">#{iid}</span>
          <span className={`mt-1 block leading-snug font-medium ${done ? "text-muted" : ""}`}>{title}</span>
        </span>
        {people.length > 0 && (
          <span className="flex shrink-0 -space-x-1.5">
            {people.map((username) => (
              <Agent key={username} username={username} size={24} />
            ))}
          </span>
        )}
      </span>
      <span className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        {domain ? <Domain name={domain} /> : <span className="text-[12.5px] text-faint">sans domaine</span>}
        {done && <span className="ml-auto text-[12px] text-faint">à l'instant</span>}
      </span>
      {children && <span className="mt-3 flex flex-wrap gap-1.5">{children}</span>}
      {take && <span className="take">Je prends</span>}
    </div>
  );
}

/** Les quatre colonnes, et ce qui fait passer de l'une à l'autre. */
export function Lifecycle() {
  const steps: { column: ColumnKey; by: string | null }[] = [
    { column: "idea", by: null },
    { column: "todo", by: "« On la fait »" },
    { column: "doing", by: "« Je prends »" },
    { column: "done", by: "fusion de la merge request" },
  ];
  return (
    <ol className="m-0 flex list-none flex-col gap-1.5 p-0 md:flex-row md:items-center md:gap-0" aria-label="Les quatre colonnes du tableau">
      {steps.map(({ column, by }) => (
        <li key={column} className={`flex flex-col gap-1.5 md:flex-row md:items-center md:gap-0 ${by ? "md:flex-1" : ""}`}>
          {by && (
            <span className="flex items-center gap-2 pl-4 text-[12px] text-muted md:flex-1 md:flex-col md:gap-1 md:px-2 md:pl-2 md:text-center">
              <span aria-hidden="true" className="text-faint md:hidden">
                ↓
              </span>
              <span>{by}</span>
              <i className="flow-line hidden w-full md:block" data-dir="right" aria-hidden="true" />
            </span>
          )}
          <span className="chiptile flex items-center gap-2.5 font-semibold whitespace-nowrap">
            <ColumnGlyph column={column} />
            {COLUMN_NAMES[column]}
          </span>
        </li>
      ))}
    </ol>
  );
}

/* ───────────── Le système en un schéma ───────────── */

function Flow({ toHub, fromHub, side, at }: { toHub?: string; fromHub?: string; side: "left" | "right"; at: string }) {
  // À gauche du centre, « vers GitLab » pointe à droite ; à droite du centre, à gauche.
  const inward = side === "left" ? "right" : "left";
  const outward = side === "left" ? "left" : "right";
  return (
    <div className={`flex flex-col justify-center gap-1 px-4 text-[12px] text-muted lg:gap-2.5 lg:px-2 lg:text-center ${at}`}>
      {fromHub && (
        <span>
          <span aria-hidden="true" className="mr-1.5 text-faint lg:hidden">
            ↓
          </span>
          {fromHub}
          <i className="flow-line mt-1 hidden lg:block" data-dir={outward} aria-hidden="true" />
        </span>
      )}
      {toHub && (
        <span>
          <span aria-hidden="true" className="mr-1.5 text-faint lg:hidden">
            ↑
          </span>
          {toHub}
          <i className="flow-line mt-1 hidden lg:block" data-dir={inward} aria-hidden="true" />
        </span>
      )}
    </div>
  );
}

function MapNode({ name, children, at }: { name: string; children: ReactNode; at: string }) {
  return (
    <div className={`chiptile ${at}`}>
      <div className="font-semibold">{name}</div>
      <p className="mt-1 text-[12.5px] leading-snug text-muted">{children}</p>
    </div>
  );
}

/** GitLab au centre ; le tableau de bord, Discord, le poste de chacun et l'aperçu web autour. */
export function SystemMap({ branch, channels }: { branch: string; channels: string }) {
  return (
    <div className="grid gap-2 lg:grid-cols-[minmax(0,1fr)_128px_minmax(0,1.05fr)_128px_minmax(0,1fr)] lg:grid-rows-2 lg:gap-x-0 lg:gap-y-3">
      <div className="sysmap-hub lg:col-start-3 lg:row-span-2 lg:row-start-1">
        <div className="text-[12px] font-medium text-lime">La seule source de vérité</div>
        <div className="mt-0.5 text-[19px] font-semibold tracking-[-0.02em]">GitLab</div>
        <ul className="m-0 mt-3 list-none space-y-1.5 p-0 text-[13px] text-muted">
          <li>Les tâches (ses « issues »)</li>
          <li>Le code et ses branches</li>
          <li>Les merge requests et leurs relectures</li>
          <li>Les pipelines, qui vérifient le code</li>
        </ul>
      </div>

      <Flow side="left" at="lg:col-start-2 lg:row-start-1" fromHub="lit en direct" toHub="écrit tes actions" />
      <MapNode name="Tableau de bord" at="lg:col-start-1 lg:row-start-1">
        Montre tout, tout le temps. Prendre une tâche, la déplacer, noter une idée : chaque clic s'écrit dans GitLab.
      </MapNode>

      <Flow side="left" at="lg:col-start-2 lg:row-start-2" fromHub="annonce ce qui bouge" toHub="écrit tes commandes" />
      <MapNode name="Discord" at="lg:col-start-1 lg:row-start-2">
        Le bot prévient dans {channels} et rappelle les échéances. Ses commandes écrivent aussi dans GitLab.
      </MapNode>

      <Flow side="right" at="lg:col-start-4 lg:row-start-1" toHub="tu pousses ta branche" />
      <MapNode name="Ton PC" at="lg:col-start-5 lg:row-start-1">
        Tu codes sur une branche, tu la pousses, puis tu ouvres une merge request pour la faire relire.
      </MapNode>

      <Flow side="right" at="lg:col-start-4 lg:row-start-2" fromHub="publie à chaque fusion" />
      <MapNode name="Aperçu web du jeu" at="lg:col-start-5 lg:row-start-2">
        Le jeu, jouable dans un navigateur. Il se republie tout seul à chaque fusion sur <span className="mono">{branch}</span>.
      </MapNode>
    </div>
  );
}

/* ───────────── Discord ───────────── */

/** Une annonce du bot, comme elle apparaît dans le salon des tâches. */
export function DiscordMessage({
  bot,
  header,
  title,
  state,
  fields,
  button,
  color = "var(--muted)",
}: {
  bot: string;
  header: string;
  title: string;
  state: ReactNode;
  fields: [string, string][];
  button?: string;
  color?: string;
}) {
  return (
    <div className="dm">
      <span className="av" style={{ "--s": "34px", "--ac": "var(--lime)" } as CSSProperties}>
        {bot.replace(/^(le|la|l')\s*/i, "").slice(0, 1).toUpperCase()}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className="font-semibold">{bot}</span>
          <span className="rounded bg-blue px-1 text-[10px] font-bold text-[#141517]">APP</span>
          <span className="text-[11.5px] text-faint">aujourd'hui à 14:02</span>
        </div>
        <div className="dm-embed" style={{ "--c": color } as CSSProperties}>
          <div className="text-[12px] text-muted">{header}</div>
          <div className="mt-0.5 font-semibold text-blue">{title}</div>
          <div className="mt-1 text-[13px] text-muted">{state}</div>
          <dl className="m-0 mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[12.5px]">
            {fields.map(([name, value]) => (
              <div key={name}>
                <dt className="font-semibold">{name}</dt>
                <dd className="m-0 text-muted">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        {button && <span className="mt-2 inline-flex h-8 items-center rounded-lg bg-tile3 px-3.5 text-[13px] font-medium">{button}</span>}
      </div>
    </div>
  );
}

/** Une commande du bot, comme on la tape dans Discord. */
export function SlashCommand({ name, args }: { name: string; args?: [string, string][] }) {
  return (
    <span className="slash">
      <b>/{name}</b>
      {args?.map(([key, value]) => (
        <span key={key}>
          <span className="text-faint">{key}:</span> {value}
        </span>
      ))}
    </span>
  );
}

/* ───────────── Git ───────────── */

function Marker({ x, y, n }: { x: number; y: number; n: number }) {
  return (
    <g>
      <circle cx={x} cy={y} r="10.5" fill="var(--fg)" />
      <text x={x} y={y + 4.5} textAnchor="middle" fontSize="13" fontWeight="700" fill="#141517">
        {n}
      </text>
    </g>
  );
}

/** La branche d'une tâche : elle part de la branche principale, reçoit des commits, puis y revient. */
export function GitGraph({ main, branch }: { main: string; branch: string }) {
  return (
    <svg
      viewBox="0 0 420 150"
      role="img"
      aria-label={`Schéma : la branche ${branch} part de ${main}, reçoit trois commits, passe par une merge request, puis est fusionnée dans ${main}.`}
      className="block w-full max-w-[640px]"
    >
      {/* La branche principale */}
      <line x1="14" y1="108" x2="406" y2="108" stroke="var(--faint)" strokeWidth="2" strokeLinecap="round" />
      {/* La branche de la tâche : montée, travail, puis merge request en pointillés jusqu'à la fusion */}
      <path d="M92 108 C 122 108, 122 50, 152 50 L 272 50" fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinecap="round" />
      <path d="M272 50 C 306 50, 306 108, 340 108" fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinecap="round" strokeDasharray="2 6" />

      <circle cx="44" cy="108" r="5.5" fill="var(--faint)" />
      <circle cx="92" cy="108" r="5.5" fill="var(--faint)" />
      <circle cx="166" cy="50" r="5.5" fill="var(--blue)" />
      <circle cx="212" cy="50" r="5.5" fill="var(--blue)" />
      <circle cx="258" cy="50" r="5.5" fill="var(--blue)" />
      <circle cx="340" cy="108" r="7" fill="var(--green)" />

      <text x="14" y="135" fontSize="13" fill="var(--muted)" fontFamily="var(--font-mono)">
        {main}
      </text>
      <text x="152" y="30" fontSize="13" fill="var(--blue)" fontFamily="var(--font-mono)">
        {branch}
      </text>

      <Marker x={92} y={133} n={1} />
      <Marker x={212} y={76} n={2} />
      <Marker x={314} y={62} n={3} />
      <Marker x={340} y={135} n={4} />
    </svg>
  );
}

/** Un nom décortiqué : chaque morceau porte sa légende. */
export function Anatomy({ parts }: { parts: { text: string; label?: string }[] }) {
  return (
    <div className="flex flex-wrap items-start gap-x-1 gap-y-3">
      <span className="sr-only">{parts.map((p) => p.text).join("")} :</span>
      {parts.map((part, index) =>
        part.label ? (
          <span key={index} className="flex flex-col items-center gap-1.5">
            <span className="part" aria-hidden="true">
              {part.text}
            </span>
            <span className="text-[11.5px] leading-tight text-muted">
              <span className="sr-only">« {part.text.trim()} » : </span>
              {part.label}
            </span>
          </span>
        ) : (
          <span key={index} className="mono py-[5px] text-[13px] text-faint" aria-hidden="true">
            {part.text}
          </span>
        ),
      )}
    </div>
  );
}

/** Des commandes à recopier. Les lignes qui commencent par « # » sont des commentaires. */
export function CodeBlock({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // presse-papiers refusé : le texte reste sélectionnable à la main
    }
  };
  return (
    <div className="codeblock">
      <pre>
        <code>
          {code.split("\n").map((line, index) => (
            <span key={index} className={line.trimStart().startsWith("#") ? "text-faint" : undefined}>
              {line}
              {"\n"}
            </span>
          ))}
        </code>
      </pre>
      <button type="button" className="chip" onClick={() => void copy()}>
        {copied ? "Copié ✓" : "Copier"}
      </button>
    </div>
  );
}

/* ───────────── Vignettes des écrans ───────────── */

export type ScreenKey = "today" | "board" | "team" | "deadlines" | "project" | "ai" | "weekly";

const SOFT = "var(--tile-3)";

const SCREEN_ART: Record<ScreenKey, ReactNode> = {
  today: (
    <>
      <rect x="4" y="4" width="50" height="52" rx="7" fill="var(--hero)" />
      <circle cx="22" cy="30" r="12" fill="none" stroke="var(--fg)" strokeWidth="3" strokeDasharray="48 76" strokeLinecap="round" transform="rotate(-90 22 30)" />
      <circle cx="22" cy="30" r="6.5" fill="none" stroke="var(--lime)" strokeWidth="3" strokeDasharray="24 41" strokeLinecap="round" transform="rotate(-90 22 30)" />
      <rect x="39" y="22" width="10" height="16" rx="2" fill={SOFT} />
      <rect x="58" y="4" width="34" height="24" rx="6" fill={SOFT} />
      <rect x="58" y="32" width="34" height="24" rx="6" fill={SOFT} />
    </>
  ),
  board: (
    <>
      {[4, 27, 50, 73].map((x, column) => (
        <g key={x}>
          <rect x={x} y="4" width="19" height="52" rx="5" fill="var(--tile)" />
          {[0, 1, 2].slice(0, 3 - (column % 2)).map((row) => (
            <rect key={row} x={x + 3} y={9 + row * 13} width="13" height="9" rx="2.5" fill={column === 2 ? "var(--blue)" : column === 3 ? "var(--green)" : SOFT} />
          ))}
        </g>
      ))}
    </>
  ),
  team: (
    <>
      {[0, 1, 2].map((row) => (
        <g key={row}>
          <circle cx="13" cy={13 + row * 17} r="6" fill={["hsl(20 70% 80%)", "hsl(200 70% 80%)", "hsl(120 70% 80%)"][row]} />
          <rect x="25" y={9.5 + row * 17} width={[52, 38, 46][row]} height="7" rx="3.5" fill={SOFT} />
          <rect x="82" y={9.5 + row * 17} width="10" height="7" rx="3.5" fill={row === 1 ? "var(--amber)" : "var(--blue)"} />
        </g>
      ))}
    </>
  ),
  deadlines: (
    <>
      <line x1="10" y1="22" x2="86" y2="22" stroke={SOFT} strokeWidth="3" strokeLinecap="round" />
      {[10, 29, 48, 67, 86].map((x, index) => (
        <circle key={x} cx={x} cy="22" r="5" fill={index < 2 ? "var(--lime)" : SOFT} />
      ))}
      <rect x="4" y="38" width="88" height="7" rx="3.5" fill={SOFT} />
      <rect x="4" y="38" width="36" height="7" rx="3.5" fill="var(--lime)" />
      <rect x="4" y="50" width="54" height="5" rx="2.5" fill={SOFT} opacity="0.6" />
    </>
  ),
  project: (
    <>
      {[0, 1, 2, 3].map((row) => (
        <g key={row}>
          <rect x="4" y={6 + row * 13} width="16" height="8" rx="4" fill={row === 2 ? "var(--red)" : "var(--green)"} />
          <rect x="25" y={7 + row * 13} width={[58, 44, 52, 36][row]} height="6" rx="3" fill={SOFT} />
        </g>
      ))}
    </>
  ),
  ai: (
    <>
      <line x1="6" y1="52" x2="90" y2="52" stroke={SOFT} strokeWidth="2" strokeLinecap="round" />
      {[14, 26, 20, 38, 30, 44].map((height, index) => (
        <rect key={index} x={10 + index * 13.5} y={50 - height} width="9" height={height} rx="2.5" fill="var(--viz)" />
      ))}
    </>
  ),
  weekly: (
    <>
      {[0, 1, 2, 3].map((row) => (
        <g key={row}>
          <rect x="6" y={6 + row * 13} width="9" height="9" rx="3" fill={row < 2 ? "var(--green)" : "none"} stroke={row < 2 ? "none" : SOFT} strokeWidth="2" />
          <rect x="21" y={7.5 + row * 13} width={[60, 48, 66, 40][row]} height="6" rx="3" fill={SOFT} />
        </g>
      ))}
    </>
  ),
};

/** Petit croquis d'un écran, pour le reconnaître d'un coup d'œil. Décoratif : le nom de l'écran est écrit à côté. */
export function ScreenThumb({ screen }: { screen: ScreenKey }) {
  return (
    <svg viewBox="0 0 96 60" width="96" height="60" aria-hidden="true" className="flex-none">
      {SCREEN_ART[screen]}
    </svg>
  );
}
