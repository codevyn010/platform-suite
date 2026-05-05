import React, { useState, useMemo } from 'react';
import { useAuth } from '../context/AuthContext';
import Navbar from '../components/Navbar';
import CandidateCard from '../components/CandidateCard';
import { Search, Briefcase } from 'lucide-react';
import recommendationsData from '../assets/final_three_tier_data.json';

const SourcingPage = () => {
  const { user } = useAuth();
  const [searchTerm, setSearchTerm] = useState("Senior Python Developer");

  const suggestions = useMemo(() => {
    if (!recommendationsData) return [];
    const titles = new Set();
    recommendationsData.forEach(u => 
      u.opportunity_recommendations.forEach(r => titles.add(r.opportunity_title))
    );
    return Array.from(titles).sort();
  }, []);

  const results = useMemo(() => {
    if (!recommendationsData) return [];
    const cleanSearch = searchTerm.trim().toLowerCase();

    return recommendationsData.flatMap(user => {
      const match = user.opportunity_recommendations.find(
        r => r.opportunity_title.toLowerCase() === cleanSearch
      );
      return match ? [{ ...match, display_name: user.user_id }] : [];
    }).sort((a, b) => b.final_score - a.final_score);
  }, [searchTerm]);

  return (
    <div className="min-h-screen bg-brand-gray pb-24 font-sans text-oxford-blue">
      <Navbar />
      
      <main className="max-w-6xl mx-auto px-8 py-16">
        {/* SEARCH BAR */}
        <div className="mb-16 bg-white p-12 rounded-[3.5rem] border border-border-light shadow-sm flex flex-col md:flex-row justify-between items-center gap-10 animate-in fade-in duration-700">
          <div className="space-y-3 text-center md:text-left">
            <p className="text-green-3 font-black text-[10px] uppercase tracking-[0.5em]">Employer Portal</p>
            <h1 className="text-4xl font-black text-oxford-blue tracking-tighter">
              Sourcing for <span className="text-brand-green">{searchTerm}</span>
            </h1>
          </div>
          <div className="relative w-full md:w-96">
            <Search className="absolute left-6 top-1/2 -translate-y-1/2 text-text-muted" size={20} />
            <input 
              list="search-list" 
              value={searchTerm} 
              onChange={(e) => setSearchTerm(e.target.value)} 
              autoComplete="off" 
              className="w-full pl-16 pr-8 py-6 bg-brand-gray border border-border-light rounded-[2rem] text-oxford-blue font-bold outline-none focus:ring-4 focus:ring-brand-green/20 focus:border-brand-green transition-all" 
            />
            <datalist id="search-list">
              {suggestions.map((opt, i) => <option key={i} value={opt} />)}
            </datalist>
          </div>
        </div>

        <section className="space-y-8">
          {results.length > 0 ? (
            results.map((item, index) => (
              <CandidateCard key={index} candidate={item} rank={index + 1} />
            ))
          ) : (
            <div className="text-center py-24 bg-slate-50 rounded-[3rem] border-2 border-dashed border-slate-200">
              <p className="text-slate-400 font-bold uppercase tracking-widest text-xs">No matching results found</p>
            </div>
          )}
        </section>
      </main>
    </div>
  );
};

export default SourcingPage;
