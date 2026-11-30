import { useRef, useState, type FocusEvent, type PointerEvent, type ReactNode } from "react";

/*
 * Petits graphiques de l'écran « Transparence IA ». Une seule série par graphique, donc une seule couleur
 * (--viz) et pas de légende : le titre de la tuile dit ce qui est tracé. Les valeurs sont écrites en clair à côté
 * des barres, et le tableau des sessions donne le détail : l'infobulle ajoute, elle ne cache rien.
 */

interface Tip {
  x: number;
  y: number;
  value: string;
  label: string;
}

/** Infobulle commune : la valeur d'abord, le libellé ensuite. Suit le survol comme le focus clavier. */
function useTip() {
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip | null>(null);

  const show = (target: Element, value: string, label: string) => {
    const host = box.current?.getBoundingClientRect();
    const mark = target.getBoundingClientRect();
    if (!host) return;
    setTip({ x: mark.left - host.left + mark.width / 2, y: mark.top - host.top, value, label });
  };

  const bind = (value: string, label: string) => ({
    onPointerEnter: (event: PointerEvent<HTMLElement>) => show(event.currentTarget, value, label),
    onPointerLeave: () => setTip(null),
    onFocus: (event: FocusEvent<HTMLElement>) => show(event.currentTarget, value, label),
    onBlur: () => setTip(null),
  });

  const node = tip && (
    <div className="viz-tip" role="status" style={{ left: tip.x, top: tip.y }}>
      <strong>{tip.value}</strong>
      <span>{tip.label}</span>
    </div>
  );
  return { box, bind, node };
}

export interface BarRow {
  key: string;
  /** Ce qui s'affiche à gauche de la barre. */
  label: ReactNode;
  /** Le même libellé en texte brut, pour l'infobulle et les lecteurs d'écran. */
  name: string;
  value: number;
}

/** Barres horizontales alignées sur une même base, une ligne par catégorie, la valeur au bout. */
export function BarList({ rows, unit }: { rows: BarRow[]; unit: (n: number) => string }) {
  const { box, bind, node } = useTip();
  const max = Math.max(1, ...rows.map((r) => r.value));
  const total = rows.reduce((sum, r) => sum + r.value, 0);

  return (
    <div ref={box} className="relative">
      <ul className="m-0 list-none space-y-1 p-0">
        {rows.map((row) => {
          const share = total > 0 ? Math.round((row.value / total) * 100) : 0;
          return (
            <li
              key={row.key}
              tabIndex={0}
              className="viz-row"
              aria-label={`${row.name} : ${unit(row.value)}, ${share} %`}
              {...bind(unit(row.value), `${row.name} · ${share} % du total`)}
            >
              <span className="min-w-0 truncate text-[13.5px]">{row.label}</span>
              <span className="viz-track" aria-hidden="true">
                {row.value > 0 && <i style={{ width: `${(row.value / max) * 100}%` }} />}
              </span>
              <span className="w-7 text-right text-[13.5px] font-semibold tabular-nums">{row.value}</span>
            </li>
          );
        })}
      </ul>
      {node}
    </div>
  );
}

export interface ColumnDatum {
  key: string;
  value: number;
  /** Libellé complet, pour l'infobulle : « Semaine du 23 novembre ». */
  name: string;
  /** Repère sous l'axe ; vide pour ne rien écrire sous cette colonne. */
  tick: string;
}

/** Colonnes dans le temps : une par période, posées sur une même base. */
export function Columns({ data, unit }: { data: ColumnDatum[]; unit: (n: number) => string }) {
  const { box, bind, node } = useTip();
  const max = Math.max(1, ...data.map((d) => d.value));
  // Graduations rondes : la moitié et le maximum, seulement si elles diffèrent.
  const ticks = max >= 2 ? [max, Math.round(max / 2)] : [max];

  return (
    <div ref={box} className="relative">
      <div className="viz-plot">
        {ticks.map((tick) => (
          <div key={tick} className="viz-grid" style={{ bottom: `${(tick / max) * 100}%` }}>
            <span>{tick}</span>
          </div>
        ))}
        <div className="viz-columns">
          {data.map((d) => (
            <div
              key={d.key}
              tabIndex={0}
              className="viz-slot"
              aria-label={`${d.name} : ${unit(d.value)}`}
              {...bind(unit(d.value), d.name)}
            >
              {d.value > 0 && <i style={{ height: `${(d.value / max) * 100}%` }} />}
            </div>
          ))}
        </div>
      </div>
      <div className="viz-axis" aria-hidden="true">
        {data.map((d) => (
          <span key={d.key}>{d.tick}</span>
        ))}
      </div>
      {node}
    </div>
  );
}
