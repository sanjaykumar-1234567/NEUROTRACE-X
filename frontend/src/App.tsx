import { Suspense, lazy, useEffect, useState } from 'react';
import {
  Activity,
  ArrowRightLeft,
  BookOpenCheck,
  Brain,
  BrainCircuit,
  Compass,
  Cpu,
  FlaskConical,
  GitBranch,
  GraduationCap,
  HelpCircle,
  LineChart as LineChartIcon,
  LogOut,
  Menu,
  Microscope,
  Network,
  Route,
  Sliders,
  Sparkles,
  Target,
  X,
} from 'lucide-react';
import { AuthGate } from './components/AuthGate';
import { Badge, LoadingState } from './components/ui/Card';
import { api, getStoredToken, setStoredToken } from './services/api';
import type { User } from './types/api';

const CommandCenter = lazy(() => import('./sections/CommandCenter').then((m) => ({ default: m.CommandCenter })));
const ExplorationStudios = lazy(() => import('./sections/ExplorationStudios').then((m) => ({ default: m.ExplorationStudios })));
const CognitiveIntelligenceSection = lazy(() => import('./sections/CognitiveIntelligenceSection').then((m) => ({ default: m.CognitiveIntelligenceSection })));
const KnowledgeIntelligence = lazy(() => import('./sections/KnowledgeIntelligence').then((m) => ({ default: m.KnowledgeIntelligence })));
const MemoryIntelligence = lazy(() => import('./sections/MemoryIntelligence').then((m) => ({ default: m.MemoryIntelligence })));
const PredictionSimulationLab = lazy(() => import('./sections/PredictionSimulationLab').then((m) => ({ default: m.PredictionSimulationLab })));
const AdaptiveLearningStudio = lazy(() => import('./sections/AdaptiveLearningStudio').then((m) => ({ default: m.AdaptiveLearningStudio })));
const LearningBehaviourLab = lazy(() => import('./sections/LearningBehaviourLab').then((m) => ({ default: m.LearningBehaviourLab })));
const ResearchEducatorLab = lazy(() => import('./sections/ResearchEducatorLab').then((m) => ({ default: m.ResearchEducatorLab })));

const CognitiveDependencyObservatory = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.CognitiveDependencyObservatory })));
const CounterfactualLearningLab = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.CounterfactualLearningLab })));
const KnowledgeEvolutionObservatory = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.KnowledgeEvolutionObservatory })));
const CognitiveUncertaintyInvestigator = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.CognitiveUncertaintyInvestigator })));
const KnowledgeTransferLab = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.KnowledgeTransferLab })));
const InterventionEffectivenessObservatory = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.InterventionEffectivenessObservatory })));
const LearningPathIntelligence = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.LearningPathIntelligence })));
const ResearchExperimentationStudio = lazy(() => import('./sections/ResearchModules').then((m) => ({ default: m.ResearchExperimentationStudio })));

type SectionId =
  | 'command-center'
  | 'learning-studios'
  | 'cognitive-intelligence'
  | 'knowledge-graph'
  | 'memory-retention'
  | 'prediction-simulation'
  | 'adaptive-learning'
  | 'learning-behaviour'
  | 'ml-research'
  | 'educator-intelligence'
  | 'dependency-observatory'
  | 'counterfactual-lab'
  | 'knowledge-evolution'
  | 'uncertainty-investigator'
  | 'transfer-lab'
  | 'intervention-observatory'
  | 'learning-path'
  | 'research-studio';

const LEGACY_SECTION_MAP: Record<string, SectionId> = {
  exploration: 'learning-studios',
  knowledge: 'knowledge-graph',
  memory: 'memory-retention',
  behaviour: 'learning-behaviour',
  studio: 'adaptive-learning',
  research: 'ml-research',
};

const NAV_ITEMS: Array<{
  id: SectionId;
  label: string;
  icon: typeof Compass;
  group: 'core' | 'research';
  educatorOnly?: boolean;
}> = [
  { id: 'command-center', label: 'Command Center', icon: Compass, group: 'core' },
  { id: 'learning-studios', label: 'Learning Studios', icon: Sparkles, group: 'core' },
  { id: 'cognitive-intelligence', label: 'Cognitive Intelligence', icon: Cpu, group: 'core' },
  { id: 'knowledge-graph', label: 'Knowledge Graph Explorer', icon: GitBranch, group: 'core' },
  { id: 'memory-retention', label: 'Memory & Retention Lab', icon: Brain, group: 'core' },
  { id: 'prediction-simulation', label: 'Prediction & Simulation Lab', icon: Sliders, group: 'core' },
  { id: 'adaptive-learning', label: 'Adaptive Learning Center', icon: BookOpenCheck, group: 'core' },
  { id: 'learning-behaviour', label: 'Learning Behaviour Analytics', icon: Activity, group: 'core' },
  { id: 'ml-research', label: 'ML Research Center', icon: FlaskConical, group: 'core' },
  { id: 'educator-intelligence', label: 'Educator Intelligence', icon: GraduationCap, group: 'core', educatorOnly: true },
  { id: 'dependency-observatory', label: 'Cognitive Dependency Observatory', icon: Network, group: 'research' },
  { id: 'counterfactual-lab', label: 'Counterfactual Learning Lab', icon: LineChartIcon, group: 'research' },
  { id: 'knowledge-evolution', label: 'Knowledge Evolution Observatory', icon: Target, group: 'research' },
  { id: 'uncertainty-investigator', label: 'Cognitive Uncertainty Investigator', icon: HelpCircle, group: 'research' },
  { id: 'transfer-lab', label: 'Knowledge Transfer Lab', icon: ArrowRightLeft, group: 'research' },
  { id: 'intervention-observatory', label: 'Intervention Effectiveness Observatory', icon: Microscope, group: 'research' },
  { id: 'learning-path', label: 'Learning Path Intelligence', icon: Route, group: 'research' },
  { id: 'research-studio', label: 'Research Experimentation Studio', icon: FlaskConical, group: 'research' },
];

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [bootstrapping, setBootstrapping] = useState(true);
  const [activeSection, setActiveSection] = useState<SectionId>('command-center');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [apiConnected, setApiConnected] = useState<boolean | null>(null);
  const [cohortMode, setCohortMode] = useState<'real' | 'synthetic'>('real');
  const [syntheticPersonas, setSyntheticPersonas] = useState<any[]>([]);
  const [selectedPersonaId, setSelectedPersonaId] = useState<number | undefined>(undefined);

  useEffect(() => {
    api
      .health()
      .then((h) => setApiConnected(h.status === 'ok'))
      .catch(() => setApiConnected(false));

    const token = getStoredToken();
    if (!token) {
      setBootstrapping(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        api.syntheticCohortSummary().then((syn) => {
          if (syn?.personas?.length) {
            setSyntheticPersonas(syn.personas);
          }
        }).catch(() => {});
      })
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setBootstrapping(false));
  }, []);

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setActiveSection('command-center');
  };

  if (bootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#060b18]">
        <LoadingState label="Connecting to NEUROTRACE..." />
      </div>
    );
  }

  if (!user) {
    return (
      <AuthGate
        onAuthenticated={(u) => {
          setActiveSection('command-center');
          setUser(u);
          api.syntheticCohortSummary().then((syn) => {
            if (syn?.personas?.length) setSyntheticPersonas(syn.personas);
          }).catch(() => {});
        }}
      />
    );
  }

  const navigateToSection = (sec: string) => {
    const mapped = LEGACY_SECTION_MAP[sec] || (sec as SectionId);
    setActiveSection(mapped);
  };

  const navItems = NAV_ITEMS.filter((item) => !item.educatorOnly || user.role === 'educator').map((item) =>
    item.id === 'adaptive-learning' && user.role === 'educator'
      ? { ...item, label: 'Educator Intervention Studio' }
      : item
  );
  const currentNav = navItems.find((n) => n.id === activeSection) || navItems[0];
  const coreNav = navItems.filter((n) => n.group === 'core');
  const researchNav = navItems.filter((n) => n.group === 'research');

  const cohortUserId = cohortMode === 'synthetic' ? selectedPersonaId : undefined;
  const singleLearnerTargetId =
    cohortMode === 'synthetic' ? (selectedPersonaId ?? syntheticPersonas[0]?.user_id) : undefined;

  return (
    <div className="flex min-h-screen bg-[#060b18] text-slate-100">
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-68 flex-col border-r border-slate-800/80 bg-[#080e1f] transition-transform lg:static lg:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-violet-600 text-white">
              <BrainCircuit className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-100">NEUROTRACE X</div>
              <div className="text-[10px] text-slate-400">18-Module Cognitive Platform</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="rounded p-1 text-slate-400 hover:bg-slate-800 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-4">
          <div>
            <div className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              Core Platform
            </div>
            <div className="space-y-0.5">
              {coreNav.map((item) => {
                const Icon = item.icon;
                const isActive = activeSection === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setActiveSection(item.id);
                      setMobileMenuOpen(false);
                    }}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                      isActive
                        ? 'border border-blue-500/30 bg-blue-500/15 text-blue-200'
                        : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-blue-400' : 'text-slate-500'}`} />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-violet-400/80">
              Cognitive Research Lab
            </div>
            <div className="space-y-0.5">
              {researchNav.map((item) => {
                const Icon = item.icon;
                const isActive = activeSection === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setActiveSection(item.id);
                      setMobileMenuOpen(false);
                    }}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                      isActive
                        ? 'border border-violet-500/30 bg-violet-500/15 text-violet-200'
                        : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-violet-400' : 'text-slate-500'}`} />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </nav>

        <div className="border-t border-slate-800/80 p-4">
          <div className="rounded-lg border border-slate-800 bg-[#060b18] p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-xs font-semibold text-slate-200">{user.full_name}</span>
              <Badge tone={user.role === 'educator' ? 'violet' : 'blue'}>{user.role}</Badge>
            </div>
            <p className="mt-0.5 truncate text-[11px] text-slate-500">{user.email}</p>
            <button
              type="button"
              onClick={handleLogout}
              className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-md border border-slate-800 py-1.5 text-[11px] text-slate-300 hover:bg-slate-800"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 bg-[#060b18]/90 px-6 py-3.5 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <h1 className="text-base font-semibold text-slate-100">{currentNav.label}</h1>
              <p className="text-[11px] text-slate-400">
                Cognitive Learning Pattern & Knowledge Intelligence Platform
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Cohort Selector"
              value={cohortMode}
              onChange={(e) => {
                const next = e.target.value as 'real' | 'synthetic';
                setCohortMode(next);
                if (next === 'real') setSelectedPersonaId(undefined);
              }}
              className="rounded-lg border border-slate-700 bg-[#0b1328] px-2.5 py-1 text-xs text-slate-200"
            >
              <option value="real">My Learning Data (Real)</option>
              <option value="synthetic">Synthetic Research Cohort ({syntheticPersonas.length} Personas)</option>
            </select>
            {cohortMode === 'synthetic' && syntheticPersonas.length > 0 && (
              <select
                aria-label="Synthetic Persona"
                value={selectedPersonaId ?? ''}
                onChange={(e) => setSelectedPersonaId(e.target.value ? Number(e.target.value) : undefined)}
                className="max-w-[230px] rounded-lg border border-violet-500/40 bg-[#0b1328] px-2.5 py-1 text-xs text-violet-200"
              >
                <option value="">Entire Synthetic Cohort (20 Personas)</option>
                {syntheticPersonas.map((p) => (
                  <option key={p.user_id} value={p.user_id}>
                    {p.full_name} ({Math.round(p.accuracy * 100)}%)
                  </option>
                ))}
              </select>
            )}
            <Badge tone={apiConnected ? 'emerald' : 'rose'}>
              {apiConnected ? 'API Connected' : 'API Offline'}
            </Badge>
          </div>
        </header>

        <main key={`${user.id}-${user.role}-${cohortMode}-${selectedPersonaId ?? 'all'}`} className="mx-auto w-full max-w-7xl flex-1 p-6">
          {cohortMode === 'synthetic' && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-violet-500/40 bg-violet-500/10 px-4 py-2.5 text-xs text-violet-200">
              <span>
                <strong>Synthetic Research Cohort Active:</strong>{' '}
                {selectedPersonaId
                  ? `Inspecting Persona #${selectedPersonaId}`
                  : 'Aggregating all 20 synthetic_research personas (880 attempts, 200 sessions, 320 evidence records)'}
                . Real learner accounts and mastery remain isolated.
              </span>
              <Badge tone="violet">Simulated Cohort</Badge>
            </div>
          )}

          <Suspense fallback={<LoadingState label={`Loading ${currentNav.label}...`} />}>
            {activeSection === 'command-center' && (
              <CommandCenter
                currentUser={user}
                cohortMode={cohortMode}
                syntheticUserId={cohortUserId}
                onNavigateToLearn={() => navigateToSection('adaptive-learning')}
                onNavigateToSection={navigateToSection}
              />
            )}
            {activeSection === 'learning-studios' && (
              <ExplorationStudios currentUser={user} onNavigateToSection={navigateToSection} />
            )}
            {activeSection === 'cognitive-intelligence' && (
              <CognitiveIntelligenceSection currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'knowledge-graph' && (
              <KnowledgeIntelligence currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'memory-retention' && (
              <MemoryIntelligence currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'prediction-simulation' && (
              <PredictionSimulationLab currentUser={user} cohortUserId={singleLearnerTargetId} />
            )}
            {activeSection === 'adaptive-learning' && <AdaptiveLearningStudio currentUser={user} />}
            {activeSection === 'learning-behaviour' && (
              <LearningBehaviourLab currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'ml-research' && <ResearchEducatorLab currentUser={user} mode="research" />}
            {activeSection === 'educator-intelligence' && user.role === 'educator' && (
              <ResearchEducatorLab currentUser={user} mode="educator" />
            )}
            {activeSection === 'dependency-observatory' && (
              <CognitiveDependencyObservatory currentUser={user} cohortMode={cohortMode} cohortUserId={singleLearnerTargetId} />
            )}
            {activeSection === 'counterfactual-lab' && (
              <CounterfactualLearningLab currentUser={user} cohortMode={cohortMode} cohortUserId={singleLearnerTargetId} />
            )}
            {activeSection === 'knowledge-evolution' && (
              <KnowledgeEvolutionObservatory currentUser={user} cohortMode={cohortMode} cohortUserId={singleLearnerTargetId} />
            )}
            {activeSection === 'uncertainty-investigator' && (
              <CognitiveUncertaintyInvestigator currentUser={user} cohortMode={cohortMode} cohortUserId={singleLearnerTargetId} />
            )}
            {activeSection === 'transfer-lab' && (
              <KnowledgeTransferLab currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'intervention-observatory' && (
              <InterventionEffectivenessObservatory currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'learning-path' && (
              <LearningPathIntelligence currentUser={user} cohortMode={cohortMode} cohortUserId={cohortUserId} />
            )}
            {activeSection === 'research-studio' && <ResearchExperimentationStudio />}
          </Suspense>
        </main>
      </div>
    </div>
  );
}

export default App;
