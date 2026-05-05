import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../context/AuthContext';
import Navbar from '../components/Navbar';
import {
  getAdminStats,
  listUsers,
  getUserDetail,
  updateUserRole,
  deleteUser,
  listJobs,
  deleteJob,
} from '../api/admin';
import {
  Users, Briefcase, BarChart3, Shield,
  Search, X, ChevronDown, ChevronUp, Trash2,
  Loader2, RefreshCw, MapPin, Sparkles,
  CheckCircle, XCircle, Eye, ChevronLeft,
  ExternalLink, Activity, UserPlus, TrendingUp,
  Database, Heart,
} from 'lucide-react';

// ─────────────────────────────────────────────
// SIDEBAR TABS
// ─────────────────────────────────────────────
const TABS = [
  { id: 'overview', label: 'Overview', icon: BarChart3 },
  { id: 'users', label: 'Users', icon: Users },
  { id: 'jobs', label: 'Jobs', icon: Briefcase },
];

// ─────────────────────────────────────────────
// MAIN ADMIN DASHBOARD
// ─────────────────────────────────────────────
const AdminDashboard = () => {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState('overview');
  const firstName = user?.full_name?.split(' ')[0] || 'Admin';

  return (
    <div className="min-h-screen bg-brand-gray font-sans text-oxford-blue">
      <Navbar />

      <div className="flex">
        {/* ── Sidebar ── */}
        <aside className="w-56 min-h-[calc(100vh-65px)] bg-white border-r border-border-light flex flex-col justify-between sticky top-[65px] self-start">
          <div>
            {/* Admin badge */}
            <div className="px-5 pt-6 pb-4 border-b border-border-light">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 bg-oxford-blue rounded-lg flex items-center justify-center text-white font-bold text-sm">
                  {firstName.charAt(0).toUpperCase()}
                </div>
                <div>
                  <p className="text-sm font-bold text-oxford-blue truncate">{firstName}</p>
                  <p className="text-[10px] font-semibold text-green-2 uppercase tracking-wider flex items-center gap-1">
                    <Shield className="w-3 h-3" /> Admin
                  </p>
                </div>
              </div>
            </div>

            {/* Nav items */}
            <nav className="px-3 py-4 space-y-1">
              {TABS.map(tab => {
                const Icon = tab.icon;
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold transition-all ${
                      isActive
                        ? 'bg-oxford-blue text-white shadow-sm'
                        : 'text-oxford-blue/40 hover:text-oxford-blue hover:bg-brand-gray'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {tab.label}
                  </button>
                );
              })}
            </nav>
          </div>
        </aside>

        {/* ── Content ── */}
        <main className="flex-1 p-6 max-w-6xl">
          {activeTab === 'overview' && <OverviewTab />}
          {activeTab === 'users' && <UsersTab />}
          {activeTab === 'jobs' && <JobsTab />}
        </main>
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// OVERVIEW TAB
// ─────────────────────────────────────────────
const OverviewTab = () => {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchStats = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await getAdminStats();
      setStats(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchStats(); }, [fetchStats]);

  if (loading) return <LoadingState text="Loading dashboard..." />;
  if (error) return <ErrorState message={error} onRetry={fetchStats} />;
  if (!stats) return null;

  const { overview, top_locations, jobs_by_contract, jobs_by_location, system } = stats;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Dashboard</h1>
          <p className="text-sm text-oxford-blue/35 font-medium">Platform overview at a glance</p>
        </div>
        <button onClick={fetchStats} className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-oxford-blue/40 hover:text-oxford-blue bg-white border border-border-light rounded-lg hover:bg-border-light transition-all">
          <RefreshCw className="w-3 h-3" /> Refresh
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard icon={<Users className="w-5 h-5" />} label="Total Users" value={overview.total_users} color="bg-oxford-blue" />
        <KPICard icon={<UserPlus className="w-5 h-5" />} label="Seekers" value={overview.total_seekers} color="bg-green-2" />
        <KPICard icon={<Briefcase className="w-5 h-5" />} label="Total Jobs" value={overview.total_jobs} color="bg-green-3" />
        <KPICard icon={<TrendingUp className="w-5 h-5" />} label="New (7 days)" value={overview.recent_registrations} color="bg-oxford-blue" />
      </div>

      {/* Second row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard icon={<Sparkles className="w-5 h-5" />} label="With Skills" value={overview.users_with_skills} color="bg-green-2" sub={`of ${overview.total_seekers} seekers`} />
        <KPICard icon={<Heart className="w-5 h-5" />} label="With Preferences" value={overview.users_with_preferences} color="bg-green-3" sub={`of ${overview.total_seekers} seekers`} />
        <KPICard icon={<Shield className="w-5 h-5" />} label="Providers" value={overview.total_providers} color="bg-oxford-blue" />
        <KPICard icon={<Shield className="w-5 h-5" />} label="Admins" value={overview.total_admins} color="bg-oxford-blue" />
      </div>

      {/* System + Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* System Status */}
        <div className="bg-white rounded-xl border border-border-light p-5 shadow-sm">
          <h3 className="text-xs font-bold text-oxford-blue/30 uppercase tracking-wider mb-4 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5" /> System Status
          </h3>
          <div className="space-y-3">
            <StatusRow label="Database" ok={system.db_healthy} />
            <StatusRow label="API Server" ok={true} />
          </div>
        </div>

        {/* Jobs by Contract */}
        <div className="bg-white rounded-xl border border-border-light p-5 shadow-sm">
          <h3 className="text-xs font-bold text-oxford-blue/30 uppercase tracking-wider mb-4">Jobs by Contract</h3>
          <div className="space-y-2">
            {jobs_by_contract.map(item => (
              <div key={item.type} className="flex items-center justify-between">
                <span className="text-xs font-semibold text-oxford-blue/60">{formatContractType(item.type)}</span>
                <span className="text-xs font-bold text-oxford-blue">{item.count}</span>
              </div>
            ))}
            {jobs_by_contract.length === 0 && <p className="text-xs text-oxford-blue/25 italic">No data</p>}
          </div>
        </div>

        {/* Top Locations */}
        <div className="bg-white rounded-xl border border-border-light p-5 shadow-sm">
          <h3 className="text-xs font-bold text-oxford-blue/30 uppercase tracking-wider mb-4">User Locations</h3>
          <div className="space-y-2">
            {top_locations.map(loc => (
              <div key={loc.city} className="flex items-center justify-between">
                <span className="text-xs font-semibold text-oxford-blue/60 flex items-center gap-1.5">
                  <MapPin className="w-3 h-3 text-oxford-blue/25" /> {loc.city}
                </span>
                <span className="text-xs font-bold text-oxford-blue">{loc.count}</span>
              </div>
            ))}
            {top_locations.length === 0 && <p className="text-xs text-oxford-blue/25 italic">No location data</p>}
          </div>
        </div>
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// USERS TAB
// ─────────────────────────────────────────────
const UsersTab = () => {
  const [users, setUsers] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [page, setPage] = useState(0);
  const [selectedUser, setSelectedUser] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(null);
  const limit = 20;

  const fetchUsers = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await listUsers({ skip: page * limit, limit, role: roleFilter, search: search || undefined });
      setUsers(data.users);
      setTotal(data.total);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [page, roleFilter, search]);

  useEffect(() => { fetchUsers(); }, [fetchUsers]);

  const handleSearch = (e) => {
    setSearch(e.target.value);
    setPage(0);
  };

  const handleViewUser = async (userId) => {
    try {
      setDetailLoading(true);
      const data = await getUserDetail(userId);
      setSelectedUser(data.user);
    } catch (err) {
      alert(err.message);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleRoleChange = async (userId, newRole) => {
    if (!confirm(`Change role to "${newRole}"?`)) return;
    try {
      setActionLoading(userId);
      await updateUserRole(userId, newRole);
      fetchUsers();
      if (selectedUser?.id === userId) {
        setSelectedUser(prev => ({ ...prev, role: newRole }));
      }
    } catch (err) {
      alert(err.message);
    } finally {
      setActionLoading(null);
    }
  };

  const handleDeleteUser = async (userId, name) => {
    if (!confirm(`Delete user "${name}"? This cannot be undone.`)) return;
    try {
      setActionLoading(userId);
      await deleteUser(userId);
      if (selectedUser?.id === userId) setSelectedUser(null);
      fetchUsers();
    } catch (err) {
      alert(err.message);
    } finally {
      setActionLoading(null);
    }
  };

  const totalPages = Math.ceil(total / limit);

  // ── User Detail Panel ──
  if (selectedUser) {
    return (
      <div className="space-y-6">
        <button onClick={() => setSelectedUser(null)} className="flex items-center gap-1.5 text-sm font-semibold text-oxford-blue/40 hover:text-oxford-blue transition-colors">
          <ChevronLeft className="w-4 h-4" /> Back to Users
        </button>

        <div className="bg-white rounded-xl border border-border-light p-6 shadow-sm">
          <div className="flex items-start justify-between mb-6">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 bg-oxford-blue rounded-xl flex items-center justify-center text-white font-bold text-lg">
                {selectedUser.full_name?.charAt(0)?.toUpperCase() || '?'}
              </div>
              <div>
                <h2 className="text-xl font-black">{selectedUser.full_name}</h2>
                <p className="text-sm text-oxford-blue/40">{selectedUser.email}</p>
              </div>
            </div>
            <RoleBadge role={selectedUser.role} />
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <DetailField label="Phone" value={selectedUser.phone || '—'} />
            <DetailField label="City" value={selectedUser.city || '—'} />
            <DetailField label="Province" value={selectedUser.province || '—'} />
            <DetailField label="Skills" value={selectedUser.skills_count || 0} />
            <DetailField label="Has Preferences" value={selectedUser.has_preferences ? 'Yes' : 'No'} />
            <DetailField label="Registered" value={selectedUser.created_at ? new Date(selectedUser.created_at).toLocaleDateString() : '—'} />
          </div>

          {/* Skills */}
          {selectedUser.skill_labels?.length > 0 && (
            <div className="mb-6">
              <h3 className="text-xs font-bold text-oxford-blue/30 uppercase tracking-wider mb-2">Skills</h3>
              <div className="flex flex-wrap gap-1.5">
                {selectedUser.skill_labels.map((s, i) => (
                  <span key={i} className="px-2.5 py-1 bg-soft-green text-green-3 rounded-full text-[10px] font-semibold border border-green-2/20">
                    {s}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Preferences */}
          {selectedUser.preference_vector && (
            <div className="mb-6">
              <h3 className="text-xs font-bold text-oxford-blue/30 uppercase tracking-wider mb-2">Preferences</h3>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {Object.entries(selectedUser.preference_vector).map(([key, val]) => (
                  <div key={key} className="bg-brand-gray rounded-lg p-3">
                    <p className="text-[10px] font-bold text-oxford-blue/30 uppercase mb-1">{key.replace(/_/g, ' ')}</p>
                    <div className="h-1.5 bg-white rounded-full overflow-hidden border border-border-light">
                      <div className="h-full bg-green-2 rounded-full" style={{ width: `${val * 100}%` }} />
                    </div>
                    <p className="text-[10px] font-bold text-oxford-blue/50 mt-1 text-right">{(val * 100).toFixed(0)}%</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center gap-3 pt-4 border-t border-border-light">
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold text-oxford-blue/30">Change Role:</span>
              {['seeker', 'provider', 'policy_maker', 'admin'].map(r => (
                <button
                  key={r}
                  disabled={r === selectedUser.role || actionLoading === selectedUser.id}
                  onClick={() => handleRoleChange(selectedUser.id, r)}
                  className={`px-3 py-1.5 rounded-lg text-[10px] font-bold uppercase transition-all ${
                    r === selectedUser.role
                      ? 'bg-oxford-blue text-white cursor-default'
                      : 'bg-brand-gray text-oxford-blue/40 hover:bg-border-light hover:text-oxford-blue'
                  }`}
                >
                  {r.replace('_', ' ')}
                </button>
              ))}
            </div>
            <button
              onClick={() => handleDeleteUser(selectedUser.id, selectedUser.full_name)}
              disabled={actionLoading === selectedUser.id}
              className="ml-auto flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-red-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-all"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ── Users List ──
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Users</h1>
          <p className="text-sm text-oxford-blue/35 font-medium">{total} total users</p>
        </div>
      </div>

      {/* Search + Filter */}
      <div className="bg-white rounded-xl border border-border-light shadow-sm">
        <div className="flex items-center gap-3 px-4 py-3">
          <Search className="w-4 h-4 text-oxford-blue/25 flex-shrink-0" />
          <input
            type="text"
            value={search}
            onChange={handleSearch}
            placeholder="Search by name or email..."
            className="flex-1 text-sm text-oxford-blue font-medium outline-none bg-transparent placeholder:text-oxford-blue/25"
          />
          {search && (
            <button onClick={() => { setSearch(''); setPage(0); }} className="text-oxford-blue/25 hover:text-oxford-blue/50">
              <X className="w-4 h-4" />
            </button>
          )}
          <div className="h-5 w-px bg-border-light" />
          <select
            value={roleFilter}
            onChange={(e) => { setRoleFilter(e.target.value); setPage(0); }}
            className="text-xs font-semibold text-oxford-blue bg-brand-gray border border-border-light rounded-lg px-3 py-1.5 outline-none"
          >
            <option value="all">All Roles</option>
            <option value="seeker">Seekers</option>
            <option value="provider">Providers</option>
            <option value="policy_maker">Policy Makers</option>
            <option value="admin">Admins</option>
          </select>
        </div>
      </div>

      {/* Table */}
      {loading ? (
        <LoadingState text="Loading users..." />
      ) : error ? (
        <ErrorState message={error} onRetry={fetchUsers} />
      ) : (
        <div className="bg-white rounded-xl border border-border-light shadow-sm overflow-hidden">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-border-light">
                <th className="px-5 py-3 text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider">User</th>
                <th className="px-5 py-3 text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider">Role</th>
                <th className="px-5 py-3 text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider hidden md:table-cell">Location</th>
                <th className="px-5 py-3 text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider hidden lg:table-cell">Skills</th>
                <th className="px-5 py-3 text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider hidden lg:table-cell">Registered</th>
                <th className="px-5 py-3 text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map(u => (
                <tr key={u.id} className="border-b border-border-light/50 hover:bg-brand-gray/50 transition-colors">
                  <td className="px-5 py-3">
                    <div>
                      <p className="text-sm font-bold text-oxford-blue">{u.full_name}</p>
                      <p className="text-[11px] text-oxford-blue/35">{u.email}</p>
                    </div>
                  </td>
                  <td className="px-5 py-3"><RoleBadge role={u.role} /></td>
                  <td className="px-5 py-3 hidden md:table-cell">
                    <span className="text-xs text-oxford-blue/40 font-medium">
                      {u.city || '—'}
                    </span>
                  </td>
                  <td className="px-5 py-3 hidden lg:table-cell">
                    <span className="text-xs font-bold text-oxford-blue/50">{u.skills_count}</span>
                  </td>
                  <td className="px-5 py-3 hidden lg:table-cell">
                    <span className="text-xs text-oxford-blue/35">
                      {u.created_at ? new Date(u.created_at).toLocaleDateString() : '—'}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        onClick={() => handleViewUser(u.id)}
                        className="p-1.5 text-oxford-blue/25 hover:text-oxford-blue hover:bg-brand-gray rounded-lg transition-all"
                        title="View details"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleDeleteUser(u.id, u.full_name)}
                        disabled={actionLoading === u.id}
                        className="p-1.5 text-oxford-blue/15 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all"
                        title="Delete user"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {users.length === 0 && (
                <tr>
                  <td colSpan="6" className="px-5 py-12 text-center text-oxford-blue/30 text-sm font-medium">
                    No users found
                  </td>
                </tr>
              )}
            </tbody>
          </table>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between px-5 py-3 border-t border-border-light">
              <span className="text-xs text-oxford-blue/30 font-medium">
                Page {page + 1} of {totalPages}
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => setPage(p => Math.max(0, p - 1))}
                  disabled={page === 0}
                  className="px-3 py-1 text-xs font-semibold text-oxford-blue/40 bg-brand-gray rounded-lg disabled:opacity-30 hover:bg-border-light transition-all"
                >
                  Previous
                </button>
                <button
                  onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}
                  disabled={page >= totalPages - 1}
                  className="px-3 py-1 text-xs font-semibold text-oxford-blue/40 bg-brand-gray rounded-lg disabled:opacity-30 hover:bg-border-light transition-all"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// ─────────────────────────────────────────────
// JOBS TAB
// ─────────────────────────────────────────────
const JobsTab = () => {
  const [jobs, setJobs] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState('');
  const [expandedJob, setExpandedJob] = useState(null);
  const [actionLoading, setActionLoading] = useState(null);

  const fetchJobs = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await listJobs({ search: search || undefined });
      setJobs(data.jobs);
      setTotal(data.total);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => { fetchJobs(); }, [fetchJobs]);

  const handleDeleteJob = async (jobId, title) => {
    if (!confirm(`Delete job "${title}"? This cannot be undone.`)) return;
    try {
      setActionLoading(jobId);
      await deleteJob(jobId);
      fetchJobs();
    } catch (err) {
      alert(err.message);
    } finally {
      setActionLoading(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Jobs</h1>
          <p className="text-sm text-oxford-blue/35 font-medium">{total} jobs in database</p>
        </div>
      </div>

      {/* Search */}
      <div className="bg-white rounded-xl border border-border-light shadow-sm">
        <div className="flex items-center gap-3 px-4 py-3">
          <Search className="w-4 h-4 text-oxford-blue/25 flex-shrink-0" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search jobs by title..."
            className="flex-1 text-sm text-oxford-blue font-medium outline-none bg-transparent placeholder:text-oxford-blue/25"
          />
          {search && (
            <button onClick={() => setSearch('')} className="text-oxford-blue/25 hover:text-oxford-blue/50">
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Jobs List */}
      {loading ? (
        <LoadingState text="Loading jobs..." />
      ) : error ? (
        <ErrorState message={error} onRetry={fetchJobs} />
      ) : (
        <div className="space-y-3">
          {jobs.map(job => (
            <div key={job.id} className="bg-white rounded-xl border border-border-light overflow-hidden hover:shadow-sm transition-all">
              {/* Row */}
              <div
                className="flex items-center gap-4 px-5 py-4 cursor-pointer"
                onClick={() => setExpandedJob(expandedJob === job.id ? null : job.id)}
              >
                <div className="w-8 h-8 bg-green-2 rounded-lg flex items-center justify-center flex-shrink-0">
                  <Briefcase className="w-4 h-4 text-white" />
                </div>
                <div className="flex-1 min-w-0">
                  <h3 className="text-sm font-bold text-oxford-blue truncate">{job.opportunity_title}</h3>
                  <div className="flex items-center gap-3 mt-0.5">
                    {job.location && (
                      <span className="flex items-center gap-1 text-[11px] text-oxford-blue/35 font-medium">
                        <MapPin className="w-3 h-3" /> {job.location}
                      </span>
                    )}
                    {job.contract_type && (
                      <span className="text-[10px] text-oxford-blue/30 font-medium px-2 py-0.5 bg-brand-gray rounded-full">
                        {formatContractType(job.contract_type)}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span className="text-xs font-semibold text-green-2">{job.essential_skills?.length || 0} essential</span>
                  <span className="text-xs font-medium text-oxford-blue/25">{job.optional_skills?.length || 0} optional</span>
                </div>

                <div className="flex items-center gap-2">
                  {job.job_url && (
                    <a
                      href={job.job_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={(e) => e.stopPropagation()}
                      className="p-1.5 text-oxford-blue/20 hover:text-green-2 hover:bg-soft-green rounded-lg transition-all"
                      title="Open job URL"
                    >
                      <ExternalLink className="w-4 h-4" />
                    </a>
                  )}
                  <button
                    onClick={(e) => { e.stopPropagation(); handleDeleteJob(job.id, job.opportunity_title); }}
                    disabled={actionLoading === job.id}
                    className="p-1.5 text-oxford-blue/15 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all"
                    title="Delete job"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                  <div className="text-oxford-blue/20">
                    {expandedJob === job.id ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  </div>
                </div>
              </div>

              {/* Expanded */}
              {expandedJob === job.id && (
                <div className="border-t border-border-light px-5 py-5 bg-brand-gray/30">
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <div>
                      <p className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider mb-2">Essential Skills</p>
                      <div className="flex flex-wrap gap-1.5">
                        {(job.essential_skills || []).map((s, i) => (
                          <span key={i} className="px-2.5 py-1 bg-soft-green text-green-3 rounded-full text-[10px] font-semibold border border-green-2/20">{s}</span>
                        ))}
                        {(job.essential_skills || []).length === 0 && <span className="text-xs text-oxford-blue/20 italic">None</span>}
                      </div>
                    </div>
                    <div>
                      <p className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider mb-2">Optional Skills</p>
                      <div className="flex flex-wrap gap-1.5">
                        {(job.optional_skills || []).map((s, i) => (
                          <span key={i} className="px-2.5 py-1 bg-brand-gray text-oxford-blue/40 rounded-full text-[10px] font-semibold border border-border-light">{s}</span>
                        ))}
                        {(job.optional_skills || []).length === 0 && <span className="text-xs text-oxford-blue/20 italic">None</span>}
                      </div>
                    </div>
                  </div>

                  {/* Attributes */}
                  {job.attributes && Object.keys(job.attributes).length > 0 && (
                    <div className="mt-5 pt-4 border-t border-border-light">
                      <p className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider mb-2">Attributes</p>
                      <div className="flex flex-wrap gap-2">
                        {Object.entries(job.attributes).map(([key, val]) => (
                          <span key={key} className="px-2 py-1 bg-white text-[10px] font-medium text-oxford-blue/40 rounded-lg border border-border-light">
                            {key.replace(/_/g, ' ')}: <span className="font-bold text-oxford-blue/60">{val}</span>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* UUID + URL */}
                  <div className="mt-4 pt-4 border-t border-border-light flex items-center gap-4 text-[10px] text-oxford-blue/25 font-mono">
                    <span>UUID: {job.uuid}</span>
                    {job.job_url && (
                      <a href={job.job_url} target="_blank" rel="noopener noreferrer" className="text-green-2 hover:text-green-3 flex items-center gap-1">
                        <ExternalLink className="w-3 h-3" /> {job.job_url}
                      </a>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
          {jobs.length === 0 && (
            <div className="bg-white rounded-xl border border-border-light p-12 text-center">
              <Briefcase className="w-7 h-7 text-oxford-blue/15 mx-auto mb-3" />
              <p className="text-oxford-blue/40 font-semibold text-sm">No jobs found</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// ─────────────────────────────────────────────
// SHARED SUB-COMPONENTS
// ─────────────────────────────────────────────
const KPICard = ({ icon, label, value, color, sub }) => (
  <div className="bg-white rounded-xl border border-border-light p-5 shadow-sm">
    <div className="flex items-center justify-between mb-3">
      <div className={`w-10 h-10 ${color} rounded-xl flex items-center justify-center text-white`}>
        {icon}
      </div>
    </div>
    <p className="text-2xl font-black text-oxford-blue">{value}</p>
    <p className="text-xs font-semibold text-oxford-blue/35 mt-0.5">{label}</p>
    {sub && <p className="text-[10px] text-oxford-blue/20 mt-0.5">{sub}</p>}
  </div>
);

const RoleBadge = ({ role }) => {
  const styles = {
    seeker: 'bg-soft-green text-green-3 border-green-2/20',
    provider: 'bg-blue-50 text-blue-600 border-blue-200',
    policy_maker: 'bg-purple-50 text-purple-600 border-purple-200',
    admin: 'bg-oxford-blue text-white border-oxford-blue',
  };
  return (
    <span className={`px-2.5 py-1 rounded-full text-[10px] font-bold uppercase border ${styles[role] || 'bg-brand-gray text-oxford-blue/40 border-border-light'}`}>
      {role?.replace('_', ' ')}
    </span>
  );
};

const StatusRow = ({ label, ok }) => (
  <div className="flex items-center justify-between">
    <span className="text-xs font-semibold text-oxford-blue/50 flex items-center gap-2">
      <Database className="w-3.5 h-3.5 text-oxford-blue/25" />
      {label}
    </span>
    {ok ? (
      <span className="flex items-center gap-1 text-[10px] font-bold text-green-2">
        <CheckCircle className="w-3.5 h-3.5" /> Healthy
      </span>
    ) : (
      <span className="flex items-center gap-1 text-[10px] font-bold text-red-400">
        <XCircle className="w-3.5 h-3.5" /> Down
      </span>
    )}
  </div>
);

const DetailField = ({ label, value }) => (
  <div className="bg-brand-gray rounded-lg p-3">
    <p className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider mb-0.5">{label}</p>
    <p className="text-sm font-bold text-oxford-blue">{value}</p>
  </div>
);

const LoadingState = ({ text }) => (
  <div className="bg-white rounded-xl border border-border-light p-16 text-center">
    <Loader2 className="w-7 h-7 text-green-2 animate-spin mx-auto mb-3" />
    <p className="text-oxford-blue/40 font-medium text-sm">{text}</p>
  </div>
);

const ErrorState = ({ message, onRetry }) => (
  <div className="bg-white rounded-xl border border-border-light p-16 text-center">
    <XCircle className="w-7 h-7 text-red-300 mx-auto mb-3" />
    <p className="text-oxford-blue/50 font-semibold text-sm mb-1">{message}</p>
    <button onClick={onRetry} className="mt-3 px-4 py-2 bg-green-2 text-white rounded-lg font-semibold text-xs hover:bg-green-3 transition-all">
      Retry
    </button>
  </div>
);

const formatContractType = (type) => {
  if (!type) return '';
  return type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
};

export default AdminDashboard;
