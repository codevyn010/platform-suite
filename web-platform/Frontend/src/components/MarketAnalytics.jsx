import React, { useState, useMemo } from 'react';
import { Users, Briefcase, TrendingUp, ChevronDown, Assistant } from 'lucide-react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer,
  Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis
} from 'recharts';

const MarketAnalytics = ({ stats, skillStats: skills }) => {
  const displayRatio = Math.round(stats.ratio);
  const [skillDisplayCount, setSkillDisplayCount] = useState(5);
  const [gapDisplayCount, setGapDisplayCount] = useState(5);
  const [sectorDisplayCount, setSectorDisplayCount] = useState(7);

  // Calculate views for charts inside the component scope
  const { supplyView, demandView, sectorView } = useMemo(() => {
    if (!skills) {
      return { supplyView: [], demandView: [], sectorView: [] };
    }

    return {
      supplyView: (skills.supplySkills || []).slice(0, gapDisplayCount).map(skill => ({
        name: skill.name,
        supply: skill.value,
        demand: Math.round(skill.value * 0.3)
      })),
      demandView: (skills.demandSkills || []).slice(0, gapDisplayCount).map(skill => ({
        name: skill.name,
        demand: skill.value,
        supply: Math.round(skill.value * 0.4)
      })),
      sectorView: (skills.sectorData || []).slice(0, sectorDisplayCount)
    };
  }, [skills, gapDisplayCount, sectorDisplayCount]);

  return (
    <div className="max-w-5xl mx-auto animate-in fade-in slide-in-from-bottom-10 duration-1000">
      <div className="bg-white p-12 md:p-16 rounded-[3.5rem] border border-border-light shadow-sm">

        {/* CENTERED HEADING SECTION */}
        <div className="text-center mb-16">
          <div className="inline-block px-4 py-1.5 bg-soft-green rounded-full border border-green-2 mb-6">
            <p className="text-green-3 text-[9px] font-black uppercase tracking-[0.3em]">Market Intelligence Dashboard</p>
          </div>
          <h2 className="text-4xl font-black text-oxford-blue tracking-tighter uppercase mb-4 text-center">Labor Market Overview</h2>
          <div className="w-16 h-1.5 bg-brand-green mx-auto rounded-full opacity-20"></div>
        </div>

        {/* 3-CARD CENTERED GRID */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 items-stretch mb-20">
          <StatCard title="Talent Pool" val={stats.supply} sub="Verified Jobseekers" icon={<Users size={32} />} />
          <StatCard title="Unique Roles" val={stats.demand} sub="Active Opportunities" icon={<Briefcase size={32} />} />

          <div className="bg-orange-500 p-10 rounded-[2.5rem] border border-orange-600 shadow-2xl shadow-orange-200/60 flex flex-col items-center justify-center text-center relative overflow-hidden group">
            <div className="absolute -right-12 -bottom-12 text-white/10 rotate-12 transition-transform duration-1000 group-hover:rotate-0">
              <TrendingUp size={180} />
            </div>
            <p className="text-[10px] font-black text-orange-100 uppercase tracking-[0.2em] mb-6 relative z-10">Pressure Index</p>
            <p className="text-7xl font-black text-white tracking-tighter tabular-nums leading-none relative z-10">{displayRatio}:1</p>
            <p className="text-[10px] font-bold text-orange-100 uppercase mt-4 tracking-widest relative z-10 text-center">Supply per role</p>
          </div>
        </div>

        {/* SKILLS ANALYSIS GRID */}
        {skills && (
          <>
            <div className="flex justify-end mb-6">
              <div className="flex items-center gap-3">
                <label className="text-[10px] font-black text-text-muted uppercase tracking-widest">Display Skills:</label>
                <div className="relative">
                  <select
                    value={skillDisplayCount}
                    onChange={(e) => setSkillDisplayCount(Number(e.target.value))}
                    className="appearance-none bg-white border-2 border-border-light rounded-xl px-4 py-2 pr-10 text-sm font-bold text-oxford-blue cursor-pointer hover:border-brand-green focus:outline-none focus:ring-2 focus:ring-brand-green/20 transition-all"
                  >
                    <option value={5}>5 Skills</option>
                    <option value={7}>7 Skills</option>
                    <option value={10}>10 Skills</option>
                  </select>
                  <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted pointer-events-none" size={16} />
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-8 mb-20">
              {/* Top Supply Panel */}
              <div className="bg-white p-10 rounded-[2.5rem] border border-border-light shadow-sm relative group">
                <div className="flex justify-between items-start mb-8">
                  <h3 className="text-xl font-black text-oxford-blue tracking-tight">Most commonly reported skills</h3>
                  <button className="opacity-0 group-hover:opacity-100 transition-opacity px-3 py-1.5 bg-emerald-50 text-emerald-700 text-[9px] font-bold uppercase rounded-lg border border-emerald-200">Explore full data</button>
                </div>
                <div className="space-y-6">
                  {skills.supplySkills.slice(0, skillDisplayCount).map((skill, i) => {
                    const percentage = typeof skill.value === 'number' ? skill.value : parseFloat(skill.value) || 0;
                    const width = Math.max(1, Math.min(100, percentage)); // Ensure between 1% and 100%
                    return (
                      <div key={i}>
                        <div className="flex justify-between items-end mb-2">
                          <span className="text-[13px] font-bold text-oxford-blue">{skill.name}</span>
                          <span className="text-[13px] font-black text-emerald-500">{percentage}%</span>
                        </div>
                        <div className="h-3 w-full bg-brand-gray rounded-full overflow-hidden">
                          <div className="h-full bg-emerald-400 rounded-full transition-all duration-500" style={{ width: `${width}%` }}></div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Top Demand Panel */}
              <div className="bg-white p-10 rounded-[2.5rem] border border-border-light shadow-sm relative group">
                <div className="flex justify-between items-start mb-8">
                  <h3 className="text-xl font-black text-oxford-blue tracking-tight">Most Requested Skills</h3>
                  <button className="opacity-0 group-hover:opacity-100 transition-opacity px-3 py-1.5 bg-soft-green text-green-3 text-[9px] font-bold uppercase rounded-lg border border-green-2">Explore full data</button>
                </div>
                <div className="space-y-6">
                  {skills.demandSkills && skills.demandSkills.length > 0 ? (
                    skills.demandSkills.slice(0, skillDisplayCount).map((skill, i) => {
                      const percentage = typeof skill.value === 'number' ? skill.value : parseFloat(skill.value) || 0;
                      const width = Math.max(1, Math.min(100, percentage)); // Ensure between 1% and 100%
                      return (
                        <div key={i}>
                          <div className="flex justify-between items-end mb-2">
                            <span className="text-[13px] font-bold text-oxford-blue">{skill.name || 'Unknown Skill'}</span>
                            <span className="text-[13px] font-black text-green-3">{percentage}%</span>
                          </div>
                          <div className="h-3 w-full bg-brand-gray rounded-full overflow-hidden">
                            <div 
                              className="h-full rounded-full transition-all duration-500" 
                              style={{ 
                                width: `${width}%`,
                                backgroundColor: '#00FF91',
                                minWidth: width > 0 ? '2px' : '0'
                              }}
                            ></div>
                          </div>
                        </div>
                      );
                    })
                  ) : (
                    <div className="text-center text-text-muted text-sm py-4">No demand skills data available</div>
                  )}
                </div>
              </div>
            </div>
          </>
        )}

        {/* GAP VISUALIZATION CHART */}
        <div className="mb-20">
          <div className="flex items-start justify-between gap-4 mb-10">
            <div className="flex items-start gap-4">
              <div className="p-3 bg-emerald-50 rounded-xl text-emerald-600 border border-emerald-100"><TrendingUp size={24} /></div>
              <div>
                <h3 className="text-2xl font-black text-oxford-blue tracking-tight">The Gap Visualized</h3>
                <p className="text-text-muted text-[11px] font-bold uppercase tracking-widest mt-1">Supply vs Demand Comparison</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <label className="text-[10px] font-black text-text-muted uppercase tracking-widest">Display:</label>
              <div className="relative">
                <select
                  value={gapDisplayCount}
                  onChange={(e) => setGapDisplayCount(Number(e.target.value))}
                  className="appearance-none bg-white border-2 border-border-light rounded-xl px-4 py-2 pr-10 text-sm font-bold text-oxford-blue cursor-pointer hover:border-brand-green focus:outline-none focus:ring-2 focus:ring-brand-green/20 transition-all"
                >
                  <option value={5}>5 Skills</option>
                  <option value={7}>7 Skills</option>
                  <option value={10}>10 Skills</option>
                </select>
                <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" size={16} />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            <div className="bg-white p-8 rounded-[2.5rem] border border-border-light shadow-sm relative group">
              <h4 className="text-lg font-black text-oxford-blue mb-6">Supply</h4>
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={supplyView} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                    <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 8, fontWeight: 700 }} dy={8} angle={-35} height={60} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#94a3b8', fontSize: 9, fontWeight: 700 }} tickFormatter={(val) => `${val}%`} />
                    <Tooltip cursor={{ fill: '#f8fafc' }} contentStyle={{ borderRadius: '16px', border: 'none', boxShadow: '0 10px 15px -3px rgb(0 0 0 / 0.1)' }} />
                    <Bar name="Supply" dataKey="supply" fill="#34d399" radius={[4, 4, 0, 0]} barSize={30} />
                    <Bar name="Demand" dataKey="demand" fill="#3b82f6" radius={[4, 4, 0, 0]} barSize={30} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white p-8 rounded-[2.5rem] border border-border-light shadow-sm relative group">
              <h4 className="text-lg font-black text-oxford-blue mb-6">Demand</h4>
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={demandView} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                    <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: '#64748b', fontSize: 8, fontWeight: 700 }} dy={8} angle={-35} height={60} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: '#94a3b8', fontSize: 9, fontWeight: 700 }} tickFormatter={(val) => `${val}%`} />
                    <Tooltip cursor={{ fill: '#f8fafc' }} contentStyle={{ borderRadius: '16px', border: 'none', boxShadow: '0 10px 15px -3px rgb(0 0 0 / 0.1)' }} />
                    <Bar name="Supply" dataKey="supply" fill="#34d399" radius={[4, 4, 0, 0]} barSize={30} />
                    <Bar name="Demand" dataKey="demand" fill="#3b82f6" radius={[4, 4, 0, 0]} barSize={30} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>

        {/* PRESSURE INDEX BY SECTOR */}
        {skills && skills.sectorData && (
          <div className="mt-20">
            <div className="flex items-start justify-between gap-4 mb-10">
              <div className="flex items-start gap-4">
                <div className="w-14 h-14 rounded-3xl bg-violet-100 flex items-center justify-center">
                  <Assistant className="w-7 h-7 text-violet-600" />
                </div>
                <div>
                  <h3 className="text-2xl font-black text-oxford-blue tracking-tight">Pressure Index by Sector</h3>
                  <p className="text-text-muted text-sm font-bold tracking-widest uppercase opacity-70">QUALIFIED POOL VS OPPORTUNITIES (&gt;60% MATCH)</p>
                </div>
              </div>

              {/* DROPDOWN CONTROL FOR SECTOR RADAR */}
              <div className="flex items-center gap-3 mt-2">
                <label className="text-[10px] font-black text-text-muted uppercase tracking-widest">
                  Industries:
                </label>
                <div className="relative">
                  <select
                    value={sectorDisplayCount}
                    onChange={(e) => setSectorDisplayCount(Number(e.target.value))}
                    className="appearance-none bg-white border-2 border-border-light rounded-xl px-4 py-2 pr-10 text-sm font-bold text-oxford-blue cursor-pointer hover:border-brand-green focus:outline-none focus:ring-2 focus:ring-brand-green/20 transition-all shadow-sm"
                  >
                    <option value={5}>5 Sectors</option>
                    <option value={7}>7 Sectors</option>
                    <option value={10}>10 Sectors</option>
                  </select>
                  <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted pointer-events-none" size={16} />
                </div>
              </div>
            </div>

            <div className="bg-white p-12 py-16 rounded-[3.5rem] border border-border-light shadow-sm relative overflow-hidden group">
              <div className="absolute top-0 right-0 w-64 h-64 bg-violet-50 rounded-full blur-3xl opacity-20 -mr-32 -mt-32" />
              <div className="absolute bottom-0 left-0 w-64 h-64 bg-violet-50 rounded-full blur-3xl opacity-20 -ml-32 -mb-32" />

              <div className="h-[550px] w-full relative z-10 flex items-center justify-center">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart cx="50%" cy="50%" outerRadius="75%" data={sectorView}>
                    <PolarGrid stroke="#cbd5e1" strokeWidth={1} />
                    <PolarAngleAxis
                      dataKey="name"
                      tick={(props) => {
                        const { payload, x, y, textAnchor, index } = props;
                        return (
                          <g className="recharts-layer recharts-polar-angle-axis-tick">
                            <text
                              x={x}
                              y={y}
                              textAnchor={textAnchor}
                              fill="#0f172a"
                              fontSize={12}
                              fontWeight={900}
                              className="uppercase tracking-tighter"
                            >
                              <tspan x={x} dy="0.35em">{payload.value}</tspan>
                            </text>
                          </g>
                        );
                      }}
                    />
                    <PolarRadiusAxis
                      angle={90}
                      domain={[0, 'auto']}
                      axisLine={false}
                      tick={{ fill: '#94a3b8', fontSize: 10, fontWeight: 700 }}
                      tickCount={6}
                    />
                    <Radar
                      name="Pressure Index"
                      dataKey="index"
                      stroke="#8b5cf6"
                      strokeWidth={3}
                      fill="#a78bfa"
                      fillOpacity={0.45}
                      dot={{ r: 5, fill: '#7c3aed', stroke: '#fff', strokeWidth: 2 }}
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (active && payload && payload.length) {
                          const data = payload[0].payload;
                          return (
                            <div className="bg-white p-6 rounded-[2.5rem] shadow-2xl border border-violet-100 min-w-[260px] animate-in zoom-in-95">
                              <div className="flex items-center gap-3 mb-4">
                                <div className="w-8 h-8 rounded-xl bg-violet-500 flex items-center justify-center text-white font-black text-xs">
                                  {data.name.substring(0, 1)}
                                </div>
                                <p className="text-oxford-blue font-extrabold text-lg tracking-tight">{data.name}</p>
                              </div>
                              <div className="space-y-3">
                                <div className="flex justify-between items-center bg-violet-50 p-3 rounded-2xl border border-violet-100 bg-gradient-to-r from-violet-50 to-white">
                                  <span className="text-[10px] text-violet-700 font-black uppercase tracking-wider">Pressure Index</span>
                                  <span className="text-xl text-violet-600 font-black tabular-nums">{data.index.toFixed(1)}x</span>
                                </div>
                                <div className="flex justify-between px-2 pt-1 border-t border-slate-50">
                                  <span className="text-[10px] text-text-muted font-bold uppercase tracking-widest">Qualified Pool</span>
                                  <span className="text-sm font-black text-oxford-blue">{data.pool.toLocaleString()}</span>
                                </div>
                                <div className="flex justify-between px-2">
                                  <span className="text-[10px] text-text-muted font-bold uppercase tracking-widest">Active Openings</span>
                                  <span className="text-sm font-black text-oxford-blue">{data.opportunities.toLocaleString()}</span>
                                </div>
                              </div>
                            </div>
                          );
                        }
                        return null;
                      }}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              </div>

              <div className="mt-8 flex justify-center gap-4">
                <div className="px-6 py-2 bg-slate-50 border border-slate-100 rounded-full flex items-center gap-3 shadow-sm transition-transform hover:scale-105">
                  <div className="w-3 h-3 rounded-full bg-violet-500" />
                  <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest leading-none">High Supply Pressure</span>
                </div>
                <div className="px-6 py-2 bg-slate-50 border border-slate-100 rounded-full flex items-center gap-3 shadow-sm transition-transform hover:scale-105">
                  <div className="w-3 h-3 rounded-full bg-slate-400 opacity-20" />
                  <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest leading-none">Market Equilibrium</span>
                </div>
              </div>
            </div>
          </div>
        )
        }

      </div>
    </div>
  );
};

const StatCard = ({ title, val, sub, icon }) => (
  <div className="bg-brand-gray p-10 rounded-[2.5rem] border border-border-light flex flex-col items-center justify-center text-center transition-all hover:bg-white hover:shadow-sm group">
    <div className="p-4 bg-white rounded-2xl text-text-muted shadow-sm mb-6 group-hover:scale-110 transition-transform duration-500">{icon}</div>
    <p className="text-[10px] font-black text-text-muted uppercase tracking-[0.2em] mb-2">{title}</p>
    <p className="text-6xl font-black text-oxford-blue tracking-tighter tabular-nums">{val.toLocaleString()}</p>
    <p className="text-[9px] font-bold text-text-muted uppercase tracking-widest mt-6 text-center">{sub}</p>
  </div>
);

export default MarketAnalytics;