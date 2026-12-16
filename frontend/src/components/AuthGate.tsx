import { useState, type FormEvent } from 'react';
import { BrainCircuit, Lock, Mail, User as UserIcon } from 'lucide-react';
import { api, setStoredToken } from '../services/api';
import type { User, UserRole } from '../types/api';
import { ErrorBanner } from './ui/Card';

export function AuthGate({ onAuthenticated }: { onAuthenticated: (user: User) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<UserRole>('learner');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await api.login({ email, password })
          : await api.register({ email, full_name: fullName, password, role });
      setStoredToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = (demoRole: UserRole) => {
    setMode('login');
    setEmail(demoRole === 'educator' ? 'educator@neurotrace.local' : 'learner@neurotrace.local');
    setPassword('neurotrace123');
    setError(null);
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060b18] px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-[#0a1022] p-8 shadow-2xl shadow-black/50">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-violet-600 text-white shadow-lg shadow-blue-500/20">
            <BrainCircuit className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-slate-100">NEUROTRACE</h1>
            <p className="text-xs text-slate-400">Cognitive Learning Pattern & Knowledge Intelligence</p>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-2 rounded-lg border border-slate-800 bg-[#060b18] p-1">
          <button
            type="button"
            onClick={() => setMode('login')}
            className={`rounded-md py-1.5 text-xs font-medium transition ${
              mode === 'login' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode('register')}
            className={`rounded-md py-1.5 text-xs font-medium transition ${
              mode === 'register' ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {error && <ErrorBanner message={error} />}

          {mode === 'register' && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Full Name</label>
              <div className="relative">
                <UserIcon className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Ada Lovelace"
                  className="w-full rounded-lg border border-slate-800 bg-[#060b18] py-2 pl-9 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Email</label>
            <div className="relative">
              <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@neurotrace.local"
                className="w-full rounded-lg border border-slate-800 bg-[#060b18] py-2 pl-9 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
            <div className="relative">
              <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-lg border border-slate-800 bg-[#060b18] py-2 pl-9 pr-3 text-sm text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {mode === 'register' && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="w-full rounded-lg border border-slate-800 bg-[#060b18] px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              >
                <option value="learner">Learner</option>
                <option value="educator">Educator / Researcher</option>
              </select>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-gradient-to-r from-blue-600 to-violet-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-600/20 transition hover:from-blue-500 hover:to-violet-500 disabled:opacity-50"
          >
            {loading ? 'Authenticating...' : mode === 'login' ? 'Sign In to NEUROTRACE' : 'Register Account'}
          </button>
        </form>

        <div className="mt-6 border-t border-slate-800 pt-4">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Seeded Demo Accounts (Zero Fake Data)</p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => fillDemo('learner')}
              className="rounded-lg border border-slate-800 bg-[#060b18] px-3 py-2 text-left text-xs text-slate-300 transition hover:border-blue-500/40"
            >
              <div className="font-medium text-blue-300">Demo Learner</div>
              <div className="truncate text-[10px] text-slate-500">learner@neurotrace.local</div>
            </button>
            <button
              type="button"
              onClick={() => fillDemo('educator')}
              className="rounded-lg border border-slate-800 bg-[#060b18] px-3 py-2 text-left text-xs text-slate-300 transition hover:border-violet-500/40"
            >
              <div className="font-medium text-violet-300">Demo Educator</div>
              <div className="truncate text-[10px] text-slate-500">educator@neurotrace.local</div>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
