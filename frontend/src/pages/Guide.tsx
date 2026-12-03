import { useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { PageHead, Pill } from "../components/bits";
import {
  Anatomy,
  CodeBlock,
  DiscordMessage,
  Figure,
  GitGraph,
  Lifecycle,
  ScreenThumb,
  SlashCommand,
  SpecimenCard,
  SystemMap,
  type ScreenKey,
} from "../components/guideArt";
import { MOD_KEY } from "../components/Palette";
import { list, plural } from "../lib/format";
import { useModel } from "../lib/model";
import { AI_LEVELS, COLUMN_NAMES } from "../lib/voice";

/*
 * Le mode d'emploi du groupe : comment une tâche avance, et ce que font le tableau de bord, Discord et Git.
 * Les règles viennent du CONTRIBUTING.md du dépôt du jeu, qui reste la référence. Tout ce qui se règle
 * (seuils, horaires, salons, labels) est lu dans l'instantané : la page ne peut pas dire autre chose que ce que
 * fait l'outil.
 *
 * Les guillemets de cette page portent des espaces insécables (U+00A0), pour qu'un « ne reste jamais seul en fin
 * de ligne.
 */

const SECTIONS = [
  ["commencer", "Pour commencer"],
  ["tache", "La vie d'une tâche"],
  ["ou", "Où va quoi ?"],
  ["ecrans", "Le tableau de bord"],
  ["discord", "Discord"],
  ["git", "Branches et merge requests"],
  ["ia", "Avec une IA"],
  ["jouer", "Essayer le jeu"],
] as const;

/** La tâche d'exemple, suivie d'un bout à l'autre de la page. */
const TASK = { iid: 12, title: "Lampe torche", subject: "lampe-torche", mr: 7 };
const BRANCH = `feat/${TASK.iid}-${TASK.subject}`;

const SCREENS: { to: string; screen: ScreenKey; name: string; question: string }[] = [
  { to: "/", screen: "today", name: "Aujourd'hui", question: "Où en est-on, et qu'est-ce qui m'attend ?" },
  { to: "/tableau", screen: "board", name: "Tableau", question: "Qu'est-ce que je prends ?" },
  { to: "/equipe", screen: "team", name: "Équipe", question: "Qui fait quoi ?" },
  { to: "/echeances", screen: "deadlines", name: "Échéances", question: "Est-on prêts pour la prochaine ?" },
  { to: "/point", screen: "weekly", name: "Point hebdo", question: "De quoi parle-t-on à la réunion de la semaine ?" },
  { to: "/projet", screen: "project", name: "Projet", question: "Le dépôt est-il en bonne santé ?" },
  { to: "/ia", screen: "ai", name: "IA", question: "Comment utilise-t-on l'IA ?" },
];

/** « 09:00 » → « 9 h », « 10:30 » → « 10 h 30 ». */
function hour(clock: string): string {
  const [hours, minutes] = clock.split(":").map(Number);
  return minutes ? `${hours} h ${String(minutes).padStart(2, "0")}` : `${hours} h`;
}

/** La section du sommaire à l'écran : celle qui traverse le haut de la fenêtre. */
function useActiveSection(): string {
  const [active, setActive] = useState<string>(SECTIONS[0][0]);
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) if (entry.isIntersecting) setActive(entry.target.id);
      },
      { rootMargin: "-15% 0px -75% 0px" },
    );
    for (const [id] of SECTIONS) {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, []);
  return active;
}

function goTo(id: string) {
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.getElementById(id)?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  // L'adresse garde la section : « /guide#git » se partage dans Discord.
  window.history.replaceState(window.history.state, "", `#${id}`);
}

/** Lien vers une section de la page. */
function Jump({ to, children, className = "link" }: { to: string; children: ReactNode; className?: string }) {
  const onClick = (event: MouseEvent) => {
    event.preventDefault();
    goTo(to);
  };
  return (
    <a href={`#${to}`} onClick={onClick} className={className}>
      {children}
    </a>
  );
}

function Section({ id, title, lead, children }: { id: string; title: string; lead: ReactNode; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-titre`} className="tile md:p-7">
      <h2 id={`${id}-titre`} className="guide-h">
        {title}
      </h2>
      <p className="guide-lead">{lead}</p>
      <div className="mt-6">{children}</div>
    </section>
  );
}

/** Où faire un geste, et comment : « Discord · /prends 12 ». */
function Ways({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="m-0 mt-3 space-y-1.5 text-[13.5px]">
      {items.map(([where, how]) => (
        <div key={where} className="flex flex-col gap-x-3 sm:flex-row">
          <dt className="flex-none text-muted sm:w-[7.5rem]">{where}</dt>
          <dd className="m-0 min-w-0">{how}</dd>
        </div>
      ))}
    </dl>
  );
}

function Step({ title, children, figure }: { title: string; children: ReactNode; figure: ReactNode }) {
  return (
    <li>
      <div className="grid items-start gap-x-8 gap-y-4 md:grid-cols-[minmax(0,1fr)_minmax(0,290px)]">
        <div className="pt-1">
          <h3>{title}</h3>
          <div className="mt-1.5 max-w-[60ch] space-y-2 text-muted">{children}</div>
        </div>
        {figure}
      </div>
    </li>
  );
}

type Status = "done" | "todo" | "info";

function StatusGlyph({ status }: { status: Status }) {
  if (status === "done")
    return (
      <svg width="20" height="20" viewBox="0 0 20 20" role="img" aria-label="Fait" className="flex-none">
        <circle cx="10" cy="10" r="10" fill="var(--green)" />
        <path d="m5.8 10.3 2.8 2.8 5.6-5.9" fill="none" stroke="#141517" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" role="img" aria-label={status === "todo" ? "À faire" : "À vérifier toi-même"} className="flex-none">
      <circle cx="10" cy="10" r="8.75" fill="none" stroke={status === "todo" ? "var(--amber)" : "var(--faint)"} strokeWidth="2" strokeDasharray={status === "todo" ? undefined : "3 3.6"} />
    </svg>
  );
}

function Check({ status, title, children }: { status: Status; title: string; children: ReactNode }) {
  return (
    <li className="chiptile">
      <div className="flex items-center gap-2.5">
        <StatusGlyph status={status} />
        <h3>{title}</h3>
      </div>
      <p className="mt-2 text-[13px] leading-snug text-muted">{children}</p>
    </li>
  );
}

/** Une ligne « ça, ça va là ». */
function Where({ what, where, children }: { what: string; where: string; children: ReactNode }) {
  return (
    <li className="grid gap-x-8 gap-y-1 border-t border-line py-3.5 first:border-t-0 md:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
      <span>{what}</span>
      <span>
        <strong className="font-semibold">{where}</strong>
        <span className="mt-0.5 block text-[13px] text-muted">{children}</span>
      </span>
    </li>
  );
}

export function Guide() {
  const m = useModel();
  const { snap, me } = m;
  const { settings } = snap;
  const active = useActiveSection();

  // Arrivée par un lien « /guide#git » : la section n'existait pas encore quand le navigateur l'a cherchée.
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (id) document.getElementById(id)?.scrollIntoView();
  }, []);

  const main = snap.project.default_branch;
  const rules = `${snap.project.web_url}/-/blob/${main}/CONTRIBUTING.md`;
  const domain = snap.domains.find((d) => d.name === "gameplay")?.name ?? snap.domains[0]?.name;
  const channel = { board: `#${settings.channels.board}`, code: `#${settings.channels.code}`, news: `#${settings.channels.announcements}` };
  const nudge = hour(snap.automations.nudge_time);
  const reminders = list(settings.schedule.deadline_days.map((days) => `J-${days}`));

  const bot = snap.capabilities.bot;
  const linked = bot.linked.includes(me.username);
  const mine = snap.issues.filter((issue) => issue.column === "doing" && issue.assignees.includes(me.username)).length;

  return (
    <div className="guide space-y-5">
      <PageHead title="Mode d'emploi">
        <a href={rules} target="_blank" rel="noreferrer" className="capsule hover:text-fg">
          Les règles complètes ↗
        </a>
      </PageHead>

      <section className="tile tile-hero md:p-7" aria-label="Le système en un schéma">
        <p className="title m-0 text-[clamp(25px,3.2vw,38px)]">Tout part d'une tâche dans GitLab.</p>
        <p className="guide-lead">
          Le tableau de bord et Discord la montrent et la font avancer. Ton code, lui, la termine. Peu importe d'où tu agis :
          c'est écrit dans GitLab, donc tout le monde le voit partout.
        </p>
        <div className="mt-6">
          <SystemMap branch={main} channels={channel.board} />
        </div>
      </section>

      <div className="grid items-start gap-5 lg:grid-cols-[200px_minmax(0,1fr)]">
        <nav aria-label="Sommaire" className="toc">
          {SECTIONS.map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              aria-current={active === id ? "location" : undefined}
              onClick={(event) => {
                event.preventDefault();
                goTo(id);
              }}
            >
              {label}
            </a>
          ))}
        </nav>

        <div className="min-w-0 space-y-5">
          <Section id="commencer" title="Pour commencer" lead="Quatre choses à faire une fois. Ce qui peut se vérifier d'ici est déjà coché.">
            <ol className="m-0 grid list-none gap-3 p-0 sm:grid-cols-2">
              <Check status="done" title="Te connecter ici">
                C'est fait : tu lis cette page avec ton compte de l'école.
              </Check>
              <Check status={!bot.enabled ? "info" : linked ? "done" : "todo"} title="Relier ton compte Discord">
                {!bot.enabled ? (
                  "Le bot n'est pas en service pour l'instant : rien à faire de ton côté."
                ) : linked ? (
                  "Le bot te reconnaît : tes commandes Discord agissent en ton nom."
                ) : (
                  <>
                    Le bot ne t'a pas reconnu. Tape <code>/lier</code> dans Discord et choisis ton compte GitLab.
                  </>
                )}
              </Check>
              <Check status="info" title="Installer le jeu sur ton PC">
                Python, Git et Git LFS, puis le dépôt. La marche à suivre est au début de{" "}
                <a href={rules} target="_blank" rel="noreferrer" className="link">
                  CONTRIBUTING.md ↗
                </a>
                .
              </Check>
              <Check status={mine > 0 ? "done" : "todo"} title="Prendre une première tâche">
                {mine > 0 ? (
                  `Tu es sur ${mine} ${plural(mine, "tâche", "tâches")} en ce moment.`
                ) : (
                  <>
                    Tu n'as rien en cours. Choisis dans la colonne « {COLUMN_NAMES.todo} » du{" "}
                    <Link to="/tableau" className="link">
                      Tableau
                    </Link>
                    .
                  </>
                )}
              </Check>
            </ol>
          </Section>

          <Section
            id="tache"
            title="La vie d'une tâche"
            lead="Une tâche traverse quatre colonnes. À chaque étape il y a un seul geste à faire, et le dernier se fait tout seul."
          >
            <Lifecycle />

            <ol className="steps mt-8">
              <Step
                title="Quelqu'un a une idée"
                figure={
                  <Figure caption="Une idée : une fiche au contour fin, sans personne dessus.">
                    <SpecimenCard column="idea" iid={TASK.iid} title={TASK.title} domain={domain} />
                  </Figure>
                }
              >
                <p>
                  Elle se note tout de suite, en une ligne, avant d'être oubliée. Elle arrive dans la colonne « {COLUMN_NAMES.idea} » :
                  rien n'est encore décidé.
                </p>
                <Ways
                  items={[
                    [
                      "Tableau de bord",
                      <>
                        Touche <kbd>I</kbd>, ou « ＋ Idée » en haut de l'écran. {domain && <>Finir par <code>#{domain}</code> pose le domaine.</>}
                      </>,
                    ],
                    [
                      "Discord",
                      <>
                        <code>/idee</code>, sans quitter la conversation.
                      </>,
                    ],
                  ]}
                />
              </Step>

              <Step
                title="On décide de la faire"
                figure={
                  <Figure caption="Une tâche à faire que personne n'a : le bouton « Je prends » apparaît.">
                    <SpecimenCard column="todo" iid={TASK.iid} title={TASK.title} domain={domain} take />
                  </Figure>
                }
              >
                <p>
                  Au point de la semaine, on passe les idées en revue. « On la fait » l'envoie dans « {COLUMN_NAMES.todo} »,
                  « Abandonner » la ferme, et ne rien décider la laisse en idée.
                </p>
                <Ways
                  items={[
                    [
                      "Tableau de bord",
                      <>
                        Écran{" "}
                        <Link to="/point" className="link">
                          Point hebdo
                        </Link>
                        , ou en glissant la fiche d'une colonne à l'autre dans le Tableau.
                      </>,
                    ],
                    [
                      "Déjà décidée ?",
                      <>
                        Touche <kbd>T</kbd> : la tâche se crée directement dans « {COLUMN_NAMES.todo} », avec son échéance.
                      </>,
                    ],
                  ]}
                />
              </Step>

              <Step
                title="Tu la prends"
                figure={
                  <Figure caption="Ta pastille est sur la fiche : tout le monde sait que tu es dessus.">
                    <SpecimenCard column="doing" iid={TASK.iid} title={TASK.title} domain={domain} people={[me.username]} />
                  </Figure>
                }
              >
                <p>
                  Avant d'écrire la première ligne : c'est ce qui évite de faire deux fois la même chose. La tâche passe
                  « {COLUMN_NAMES.doing} » avec ta pastille. Si quelqu'un est déjà dessus, tu la rejoins : on peut être
                  plusieurs sur une tâche, et personne n'est retiré.
                </p>
                <Ways
                  items={[
                    [
                      "Tableau de bord",
                      <>
                        « Je prends » sur la fiche, ou touche <kbd>P</kbd> quand son détail est ouvert.
                      </>,
                    ],
                    [
                      "Discord",
                      <>
                        « Je prends » sous l'annonce de la tâche, ou <code>/prends {TASK.iid}</code>.
                      </>,
                    ],
                  ]}
                />
              </Step>

              <Step
                title="Tu travailles sur une branche"
                figure={
                  <Figure caption="Une branche et ses commits, nommés selon les conventions.">
                    <div className="chiptile">
                      <div className="mono text-blue">{BRANCH}</div>
                      <ul className="m-0 mt-2.5 list-none space-y-2 p-0 text-[12.5px]">
                        {["feat(player): allumer et éteindre la lampe", "feat(player): la pile se vide", "fix(player): lampe allumée en pause"].map((commit) => (
                          <li key={commit} className="flex items-baseline gap-2.5">
                            <i className="dot translate-y-[-1px]" style={{ background: "var(--blue)" }} />
                            <span className="mono min-w-0 text-[11.5px] text-fg">{commit}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </Figure>
                }
              >
                <p>
                  Une branche par tâche, jamais directement sur <code>{main}</code>. Son nom reprend le numéro de la tâche : il
                  est prêt à copier dans le détail de la tâche. Fais des petits commits, qui font chacun une seule chose.
                </p>
                <Ways
                  items={[
                    [
                      "Sur ton PC",
                      <>
                        Les commandes sont <Jump to="git">plus bas</Jump>.
                      </>,
                    ],
                  ]}
                />
              </Step>

              <Step
                title="Tu ouvres une merge request"
                figure={
                  <Figure caption="La fiche reste « En cours » et montre où en est la relecture.">
                    <SpecimenCard column="doing" iid={TASK.iid} title={TASK.title} domain={domain} people={[me.username]}>
                      <Pill color="var(--blue)">!{TASK.mr} · relecture 3 h</Pill>
                    </SpecimenCard>
                  </Figure>
                }
              >
                <p>
                  Sa description contient <code>Closes #{TASK.iid}</code> : c'est cette ligne qui relie la merge request à la
                  tâche. N'importe quel autre membre relit ton code dans GitLab et fusionne, et le pipeline vérifie qu'il
                  passe les tests. Si elle ne touche que de la doc, tu la fusionnes toi-même une fois le pipeline vert.
                </p>
                <p>
                  Sans relecture au bout de {settings.review_hours} h, le bot relance dans {channel.code} : les relecteurs
                  désignés, ou toi s'il n'y en a pas.
                </p>
                <Ways items={[["GitLab", "Après ton push, le terminal affiche le lien pour créer la merge request."]]} />
              </Step>

              <Step
                title="La merge request est fusionnée"
                figure={
                  <Figure caption={`Terminée. Elle reste ${settings.done_window_days} jours dans « ${COLUMN_NAMES.done} », puis quitte l'écran.`}>
                    <SpecimenCard column="done" iid={TASK.iid} title={TASK.title} domain={domain} people={[me.username]} />
                  </Figure>
                }
              >
                <p>
                  GitLab ferme la tâche tout seul : elle passe dans « {COLUMN_NAMES.done} », le bot l'annonce, et le jeu se
                  republie dans le navigateur. Tu n'as rien à déplacer à la main.
                </p>
              </Step>
            </ol>
          </Section>

          <Section
            id="ou"
            title="Où va quoi ?"
            lead="Tout ne va pas dans le tableau. La règle : une tâche, c'est quelque chose à produire, avec une fin qu'on peut vérifier. Ce n'est pas forcément du code : un modèle 3D, un son ou une partie d'un rapport en sont aussi."
          >
            <ul className="m-0 list-none p-0">
              <Where what="Une idée pour le jeu, pas encore décidée" where={`La colonne « ${COLUMN_NAMES.idea} »`}>
                Touche <kbd>I</kbd> ici, ou <code>/idee</code> dans Discord.
              </Where>
              <Where what="Quelque chose à produire, ou un bug à corriger" where="Une tâche">
                Touche <kbd>T</kbd> : elle arrive dans « {COLUMN_NAMES.todo} » avec son domaine, son échéance et son
                « fini quand ».
              </Where>
              <Where what="Une remarque sur une tâche précise" where="Un commentaire sur la tâche">
                Le champ « Écrire un commentaire », en bas du détail de la tâche.
              </Where>
              <Where what="Une remarque sur du code" where="Un commentaire sur la merge request">
                Dans GitLab, directement sur la ligne concernée.
              </Where>
              <Where what="Une question, une discussion" where="Discord">
                Dans le salon du sujet. Si une décision en sort, elle devient une tâche.
              </Where>
              <Where what="Une réunion, un rendez-vous" where="Un événement Discord">
                « Événements », en haut de la liste des salons. Ce qu'on y décide devient ensuite des tâches.
              </Where>
            </ul>

            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <div className="chiptile">
                <Pill color="var(--amber)">pas une tâche</Pill>
                <p className="mt-2.5 font-medium">« Réunion sur le cahier des charges »</p>
                <p className="mt-1 text-[13px] text-muted">Il n'y a rien à rendre, donc rien à vérifier.</p>
              </div>
              <div className="chiptile">
                <Pill color="var(--green)">une tâche</Pill>
                <p className="mt-2.5 font-medium">« Rédiger la répartition des tâches du cahier des charges »</p>
                <p className="mt-1 text-[13px] text-muted">Quand le texte est écrit et relu, c'est fini.</p>
              </div>
            </div>
          </Section>

          <Section
            id="ecrans"
            title="Le tableau de bord"
            lead="Chaque écran répond à une question. Ce que tu y vois vient de GitLab, en direct : le voyant « GitLab à jour », en haut à droite, le confirme."
          >
            <ul className="m-0 grid list-none gap-3 p-0 sm:grid-cols-2">
              {SCREENS.map(({ to, screen, name, question }) => (
                <li key={to}>
                  <Link to={to} className="screen chiptile h-full">
                    <ScreenThumb screen={screen} />
                    <span className="min-w-0">
                      <span className="block font-semibold">{name}</span>
                      <span className="mt-0.5 block text-[13px] leading-snug text-muted">{question}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>

            <div className="mt-7 grid gap-x-10 gap-y-7 md:grid-cols-2">
              <div>
                <h3>Raccourcis clavier</h3>
                <dl className="m-0 mt-3 space-y-2.5 text-[13.5px]">
                  {(
                    [
                      ["I", "Noter une idée, depuis n'importe quel écran"],
                      ["T", "Créer une tâche, avec son échéance"],
                      [`${MOD_KEY} K`, "Chercher une tâche, un écran, une action"],
                      ["P", "Prendre la tâche dont le détail est ouvert"],
                      ["M", "Dans le Tableau : ne voir que tes tâches"],
                      ["Échap", "Fermer ce qui est ouvert"],
                    ] as const
                  ).map(([key, effect]) => (
                    <div key={key} className="flex items-baseline gap-3">
                      <dt className="w-[4.25rem] flex-none">
                        <kbd>{key}</kbd>
                      </dt>
                      <dd className="m-0 text-muted">{effect}</dd>
                    </div>
                  ))}
                </dl>
              </div>
              <div>
                <h3>Bon à savoir</h3>
                <ul className="m-0 mt-3 list-none space-y-2.5 p-0 text-[13.5px] text-muted">
                  <li>Une action s'affiche tout de suite, puis GitLab confirme. S'il refuse, elle revient en arrière avec un message.</li>
                  <li>Glisser une fiche change sa colonne. Au doigt ou au clavier, ça se fait depuis le détail de la tâche.</li>
                  <li>Le domaine et l'échéance d'une tâche se changent dans son détail, sans passer par GitLab.</li>
                  <li>Les filtres du Tableau sont dans l'adresse : un lien filtré se partage tel quel.</li>
                  <li>Sur téléphone, le tableau de bord s'installe : menu du navigateur, « Ajouter à l'écran d'accueil ».</li>
                  {!snap.capabilities.write && (
                    <li className="text-amber">En ce moment, le tableau de bord est en lecture seule : les boutons d'action sont masqués.</li>
                  )}
                </ul>
              </div>
            </div>
          </Section>

          <Section
            id="discord"
            title="Discord"
            lead="Discord te prévient là où le groupe discute déjà. Pas besoin d'ouvrir le tableau de bord pour savoir ce qui bouge."
          >
            <div className="grid items-start gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,340px)]">
              <div>
                <h3>Ce qui arrive, et où</h3>
                <dl className="m-0 mt-3 space-y-4 text-[13.5px]">
                  <div>
                    <dt className="mono text-fg">{channel.board}</dt>
                    <dd className="m-0 mt-1 text-muted">
                      Chaque tâche créée, prise, rendue ou terminée : un seul message par tâche, mis à jour au fil de sa vie.
                      Tous les jours à {nudge}, les tâches en cours sans activité depuis {settings.stale_days} jours, en
                      mentionnant les personnes dessus.
                    </dd>
                  </div>
                  <div>
                    <dt className="mono text-fg">{channel.code}</dt>
                    <dd className="m-0 mt-1 text-muted">
                      Les merge requests et les pipelines en échec, annoncés par GitLab lui-même, en anglais. Tous les jours à{" "}
                      {nudge}, les merge requests sans relecture depuis plus de {settings.review_hours} h.
                    </dd>
                  </div>
                  <div>
                    <dt className="mono text-fg">{channel.news}</dt>
                    <dd className="m-0 mt-1 text-muted">
                      Le récap de la semaine, le {settings.schedule.recap_day} à {hour(settings.schedule.recap_time)}. Les rappels
                      d'échéance à {reminders}, à {hour(settings.schedule.deadline_time)}. Peu de messages : ne le mets pas en
                      sourdine.
                    </dd>
                  </div>
                </dl>
              </div>
              <Figure caption={`Une nouvelle tâche dans ${channel.board}. Le message change quand quelqu'un la prend ou la termine.`}>
                <DiscordMessage
                  bot="Le surveillant"
                  header="Nouvelle tâche"
                  title={`#${TASK.iid} · ${TASK.title}`}
                  state={
                    <>
                      <strong className="font-semibold text-fg">{COLUMN_NAMES.todo}</strong> · personne dessus
                    </>
                  }
                  fields={domain ? [["Domaine", domain]] : []}
                  button="Je prends"
                />
              </Figure>
            </div>

            <h3 className="mt-8">Les commandes du bot</h3>
            <p className="mt-1.5 text-[13.5px] text-muted">
              Tape <code>/</code> dans n'importe quel salon du serveur : Discord les propose.{" "}
              {bot.enabled && !bot.connected && <span className="text-amber">En ce moment, le bot est déconnecté.</span>}
            </p>
            <ul className="m-0 mt-4 list-none p-0">
              {(
                [
                  [<SlashCommand name="idee" args={[["texte", "lampe qui grésille"]]} />, "Note une idée.", "toi seul"],
                  [<SlashCommand name="prends" args={[["numero", String(TASK.iid)]]} />, `Te met sur la tâche et la passe « ${COLUMN_NAMES.doing} ».`, "toi seul"],
                  [<SlashCommand name="moi" />, "Tes tâches.", "toi seul"],
                  [<SlashCommand name="taches" />, "Les tâches en cours et à faire, par domaine ou par personne si tu veux.", "tout le salon"],
                  [<SlashCommand name="issue" args={[["numero", String(TASK.iid)]]} />, "La fiche d'une tâche, avec « Je prends » si elle est libre.", "tout le salon"],
                  [<SlashCommand name="lier" args={[["compte_gitlab", me.username]]} />, "Relie ton compte Discord à ton compte GitLab, si le bot ne t'a pas reconnu.", "tout le salon"],
                ] as [ReactNode, string, string][]
              ).map(([command, effect, audience], index) => (
                <li key={index} className="grid items-center gap-x-6 gap-y-1.5 border-t border-line py-3 first:border-t-0 md:grid-cols-[minmax(0,330px)_minmax(0,1fr)]">
                  <span className="specimen">{command}</span>
                  <span className="text-[13.5px]">
                    {effect} <span className="whitespace-nowrap text-faint">Réponse vue par {audience}.</span>
                  </span>
                </li>
              ))}
            </ul>
          </Section>

          <Section
            id="git"
            title="Branches, commits, merge requests"
            lead={
              <>
                <code>{main}</code> est toujours lançable. Personne n'y pousse directement : tout passe par une branche, puis par
                une merge request, relue par quelqu'un d'autre dès qu'elle touche au code.
              </>
            }
          >
            <div className="grid items-center gap-x-8 gap-y-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
              <GitGraph main={main} branch={BRANCH} />
              <ol className="steps" data-rail="false">
                {[
                  <>
                    Tu pars de <code>{main}</code> à jour et tu crées la branche de ta tâche.
                  </>,
                  "Tu fais des petits commits, qui font chacun une seule chose.",
                  "Tu pousses ta branche et tu ouvres la merge request : un autre membre relit le code, le pipeline vérifie.",
                  <>
                    Fusion : ton code arrive sur <code>{main}</code>, la tâche se ferme, l'aperçu web se met à jour.
                  </>,
                ].map((text, index) => (
                  <li key={index} className="pb-4 text-[13.5px] text-muted last:pb-0">
                    <span className="block pt-1">{text}</span>
                  </li>
                ))}
              </ol>
            </div>

            <div className="mt-7 grid gap-3 lg:grid-cols-2">
              <div className="chiptile">
                <h3>Le nom de la branche</h3>
                <div className="mt-3.5">
                  <Anatomy
                    parts={[
                      { text: "feat", label: "type" },
                      { text: "/" },
                      { text: String(TASK.iid), label: "numéro" },
                      { text: "-" },
                      { text: TASK.subject, label: "sujet" },
                    ]}
                  />
                </div>
                <p className="mt-3.5 text-[13px] text-muted">
                  Types : <code>feat</code> nouveauté, <code>fix</code> correction, <code>asset</code> modèle, texture ou son,{" "}
                  <code>docs</code>, <code>refactor</code>, <code>tools</code>.
                </p>
              </div>
              <div className="chiptile">
                <h3>Le titre d'un commit</h3>
                <div className="mt-3.5">
                  <Anatomy
                    parts={[
                      { text: "feat", label: "type" },
                      { text: "(" },
                      { text: "player", label: "module" },
                      { text: "):" },
                      { text: " lampe torche ", label: "description" },
                      { text: "[IA]", label: "si N3 ou N4" },
                    ]}
                  />
                </div>
                <p className="mt-3.5 text-[13px] text-muted">
                  <code>[IA]</code> se met à la fin, seulement pour une session de niveau N3 ou N4, où l'IA a écrit
                  l'essentiel. En N1 et N2, pas de tag : la ligne du registre suffit.
                </p>
              </div>
              <div className="chiptile lg:col-span-2">
                <h3>La description de la merge request</h3>
                <dl className="m-0 mt-3 grid gap-x-8 gap-y-3 text-[13px] md:grid-cols-3">
                  <div>
                    <dt>
                      <span className="part">Closes #{TASK.iid}</span>
                    </dt>
                    <dd className="m-0 mt-2 text-muted">Ferme la tâche à la fusion. Sans cette ligne, elle reste « {COLUMN_NAMES.doing} ».</dd>
                  </div>
                  <div>
                    <dt className="font-semibold">Comment tester</dt>
                    <dd className="m-0 mt-2 text-muted">Seulement si le pipeline ne suffit pas : ce qu'il faut lancer et regarder.</dd>
                  </div>
                  <div>
                    <dt className="font-semibold">La part d'IA</dt>
                    <dd className="m-0 mt-2 text-muted">Ce qu'elle a écrit, ce que tu as relu ou réécrit.</dd>
                  </div>
                </dl>
              </div>
            </div>

            <h3 className="mt-8">Les commandes, dans l'ordre</h3>
            <div className="mt-3">
              <CodeBlock
                code={[
                  `# 1. Partir de ${main} à jour`,
                  `git switch ${main}`,
                  "git pull",
                  "",
                  "# 2. Créer la branche de ta tâche",
                  `git switch -c ${BRANCH}`,
                  "",
                  "# 3. Coder, vérifier, puis faire un commit (autant de fois qu'il faut)",
                  "ruff check .",
                  "pytest",
                  "git add .",
                  'git commit -m "feat(player): lampe torche"',
                  "",
                  "# 4. Pousser : GitLab affiche le lien pour créer la merge request",
                  `git push -u origin ${BRANCH}`,
                ].join("\n")}
              />
            </div>

            <ul className="m-0 mt-5 list-none space-y-2.5 p-0 text-[13.5px] text-muted">
              <li>
                Le nom de branche est prêt à copier dans le détail de chaque tâche. Il commence par <code>feat</code> : remplace-le
                par le bon type si besoin.
              </li>
              <li>
                Relire, c'est lire les changements dans GitLab (onglet « Changes ») et pouvoir expliquer le code ensuite. Si
                on ne comprend pas, ce n'est pas prêt. Pas besoin de tout relancer chez soi : le pipeline lance les tests.
              </li>
              <li>
                La fusion vaut relecture : GitLab garde le nom de qui a fusionné. Rien à écrire avant, sauf une question, une
                correction, ou « relu, mais je préfère qu'un autre regarde aussi ».
              </li>
              <li>
                Une merge request qui ne touche que de la doc (fichiers <code>.md</code>) se fusionne sans relecture, par son
                auteur, une fois le pipeline vert. Sauf un changement des règles du groupe : on en parle d'abord.
              </li>
              <li>
                Les modèles, textures et sons passent par Git LFS : lance <code>git lfs install</code> une fois, le reste est
                automatique.
              </li>
              <li>
                Le détail est dans{" "}
                <a href={rules} target="_blank" rel="noreferrer" className="link">
                  CONTRIBUTING.md ↗
                </a>
                , qui fait foi.
              </li>
            </ul>
          </Section>

          <Section
            id="ia"
            title="Avec une IA"
            lead="L'IA est permise, à deux conditions : dire qu'on s'en est servi, et comprendre ce qu'elle a produit. En soutenance, le jury peut demander d'expliquer n'importe quel fichier."
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="chiptile">
                <h3>Une session, une trace</h3>
                <p className="mt-2 text-[13px] leading-snug text-muted">
                  Avec Claude Code, commence par <code>/debut-session</code> et termine par <code>/fin-session</code> : la session
                  laisse une ligne dans le registre <code>docs/ai/AI_LOG.md</code> et un journal. Avec un autre outil, fais-le à
                  la main en suivant <code>AGENTS.md</code>.
                </p>
              </div>
              <div className="chiptile">
                <h3>Tu relis, et tu l'écris</h3>
                <p className="mt-2 text-[13px] leading-snug text-muted">
                  La colonne « Ce que l'humain a vérifié ou modifié » du registre se remplit par toi, honnêtement : l'onglet{" "}
                  <Link to="/ia" className="link">
                    IA
                  </Link>{" "}
                  liste tes lignes en attente et ouvre la merge request pour toi. L'IA, elle, note à part ce qu'elle a
                  constaté : ta colonne n'est écrite que par toi.
                </p>
              </div>
              <div className="chiptile">
                <h3>Le cœur du jeu reste à nous</h3>
                <p className="mt-2 text-[13px] leading-snug text-muted">
                  <code>game/core/</code>, <code>game/enemies/</code>, <code>game/input/</code> et <code>game/player/</code> sont
                  écrits par les membres. L'IA y explique, relit et aide à déboguer.
                </p>
              </div>
              <div className="chiptile">
                <h3>Quatre niveaux d'usage</h3>
                <ul className="m-0 mt-2.5 list-none space-y-1.5 p-0 text-[13px] text-muted">
                  {AI_LEVELS.map((level) => (
                    <li key={level.key}>
                      <span className="mono mr-2 text-fg">{level.key}</span>
                      {level.name}
                      {(level.key === "N3" || level.key === "N4") && <span className="mono ml-2 text-fg">[IA]</span>}
                    </li>
                  ))}
                </ul>
                <p className="mt-2.5 text-[13px] leading-snug text-muted">
                  Le niveau d'une session, c'est celui de la plus grande part du travail. Le tag <code>[IA]</code> ne va
                  dans le titre des commits qu'en N3 et N4 ; la ligne du registre, elle, est obligatoire à tous les niveaux.
                </p>
              </div>
            </div>
            <p className="mt-5 text-[13.5px] text-muted">
              Tout est lu et affiché dans l'onglet{" "}
              <Link to="/ia" className="link">
                IA
              </Link>{" "}
              : c'est l'écran qu'on montrera au jury.
            </p>
          </Section>

          <Section
            id="jouer"
            title="Essayer le jeu"
            lead={`Pas besoin d'installer quoi que ce soit pour voir où en est le jeu : chaque fusion sur ${main} le republie en page web.`}
          >
            {snap.playable.play_url ? (
              <a href={snap.playable.play_url} target="_blank" rel="noreferrer" className="btn">
                Jouer dans le navigateur ↗
              </a>
            ) : (
              <p className="text-amber">L'adresse de l'aperçu web n'est pas encore renseignée dans la configuration du tableau de bord.</p>
            )}
            <ul className="m-0 mt-5 list-none space-y-2.5 p-0 text-[13.5px] text-muted">
              <li>C'est toujours la dernière version fusionnée. Clique dans la page pour que le clavier réponde.</li>
              <li>
                L'aperçu sert à essayer vite, depuis n'importe quel PC. Si quelque chose n'y marche pas, on le signale dans une
                tâche : on ne retire rien du jeu pour autant.
              </li>
              <li>
                Pour le vrai jeu, sur ton PC : <code>python -m game.main</code>.
              </li>
              <li>L'objectif du groupe : une version jouable toutes les deux semaines.</li>
            </ul>
          </Section>
        </div>
      </div>
    </div>
  );
}
