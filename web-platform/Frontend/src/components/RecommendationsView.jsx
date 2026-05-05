import React, { useState, useEffect, useMemo } from 'react';
import CandidateCard from './CandidateCard';
import { Loader2, Briefcase, Search, X, SlidersHorizontal, RefreshCw } from 'lucide-react';
import { getRecommendations } from '../api/seekers';

const RecommendationsView = ({ profileData, onSaveJob, isJobSaved, onEditProfile }) => {
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [locationFilter, setLocationFilter] = useState('all');
  const [contractFilter, setContractFilter] = useState('all');
  const [showFilters, setShowFilters] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      setLoading(true);
      setError(null);
      
      const recsResponse = await getRecommendations();
      
      if (recsResponse.success && recsResponse.opportunity_recommendations) {
        const formattedResults = recsResponse.opportunity_recommendations.map(r => ({
          ...r,
          display_name: r.opportunity_title
        }));
        setResults(formattedResults);
      } else {
        setError('No recommendations found yet');
      }
    } catch (err) {
      console.error('Error fetching data:', err);
      setError(err.message || 'Failed to load recommendations');
    } finally {
      setLoading(false);
    }
  };

  const locations = useMemo(() => {
    return [...new Set(results.map(r => r.location).filter(Boolean))].sort();
  }, [results]);

  const contractTypes = useMemo(() => {
    return [...new Set(results.map(r => r.contract_type).filter(Boolean))].sort();
  }, [results]);

  const filteredResults = useMemo(() => {
    return results.filter(r => {
      if (searchQuery) {
        const q = searchQuery.toLowerCase();
        const matchesTitle = (r.display_name || '').toLowerCase().includes(q);
        const matchesLocation = (r.location || '').toLowerCase().includes(q);
        const matchesSkills = [
          ...(r.essential_matched || []),
          ...(r.optional_matched || []),
          ...(r.essential_skills || []),
          ...(r.optional_skills || [])
        ].some(s => s.toLowerCase().includes(q));
        if (!matchesTitle && !matchesLocation && !matchesSkills) return false;
      }
      if (locationFilter !== 'all' && r.location !== locationFilter) return false;
      if (contractFilter !== 'all' && r.contract_type !== contractFilter) return false;
      return true;
    });
  }, [results, searchQuery, locationFilter, contractFilter]);

  const activeFilterCount = (locationFilter !== 'all' ? 1 : 0) + (contractFilter !== 'all' ? 1 : 0);

  const clearFilters = () => {
    setSearchQuery('');
    setLocationFilter('all');
    setContractFilter('all');
  };

  const formatContractType = (type) => {
    return type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
  };

  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <div>
          <h2 className="text-xl font-bold text-oxford-blue">Job Recommendations</h2>
          <p className="text-sm text-oxford-blue/35 font-medium mt-0.5">Based on your skills and preferences</p>
        </div>
        <button
          onClick={fetchData}
          disabled={loading}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-oxford-blue/40 hover:text-oxford-blue bg-white border border-border-light rounded-lg hover:bg-brand-gray transition-all"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Search & Filters */}
      <div className="bg-white rounded-xl border border-border-light mb-5 shadow-sm">
        <div className="flex items-center gap-3 px-4 py-3">
          <Search className="w-4 h-4 text-oxford-blue/25 flex-shrink-0" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by job title, location, or skill..."
            className="flex-1 text-sm text-oxford-blue font-medium outline-none bg-transparent placeholder:text-oxford-blue/25"
          />
          {searchQuery && (
            <button onClick={() => setSearchQuery('')} className="text-oxford-blue/25 hover:text-oxford-blue/50">
              <X className="w-4 h-4" />
            </button>
          )}
          <div className="h-5 w-px bg-border-light" />
          <button
            onClick={() => setShowFilters(!showFilters)}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
              showFilters || activeFilterCount > 0
                ? 'bg-green-2/10 text-green-3'
                : 'text-oxford-blue/40 hover:text-oxford-blue/60 hover:bg-brand-gray'
            }`}
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            Filters
            {activeFilterCount > 0 && (
              <span className="w-4 h-4 bg-green-2 text-white text-[9px] font-bold rounded-full flex items-center justify-center">
                {activeFilterCount}
              </span>
            )}
          </button>
        </div>

        {showFilters && (
          <div className="border-t border-border-light px-4 py-3 flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-2">
              <label className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider">Location</label>
              <select
                value={locationFilter}
                onChange={(e) => setLocationFilter(e.target.value)}
                className="text-xs font-semibold text-oxford-blue bg-brand-gray border border-border-light rounded-lg px-3 py-1.5 outline-none focus:border-green-2/40"
              >
                <option value="all">All Locations</option>
                {locations.map(loc => (
                  <option key={loc} value={loc}>{loc}</option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <label className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider">Type</label>
              <select
                value={contractFilter}
                onChange={(e) => setContractFilter(e.target.value)}
                className="text-xs font-semibold text-oxford-blue bg-brand-gray border border-border-light rounded-lg px-3 py-1.5 outline-none focus:border-green-2/40"
              >
                <option value="all">All Types</option>
                {contractTypes.map(type => (
                  <option key={type} value={type}>{formatContractType(type)}</option>
                ))}
              </select>
            </div>

            {activeFilterCount > 0 && (
              <button
                onClick={clearFilters}
                className="text-xs font-semibold text-oxford-blue/35 hover:text-oxford-blue/60 transition-colors ml-auto"
              >
                Clear all
              </button>
            )}
          </div>
        )}
      </div>

      {/* Results */}
      <div className="space-y-3">
        {!loading && !error && results.length > 0 && (
          <div className="flex items-center justify-between px-1">
            <span className="text-xs font-semibold text-oxford-blue/30">
              {filteredResults.length === results.length
                ? `${results.length} match${results.length !== 1 ? 'es' : ''}`
                : `${filteredResults.length} of ${results.length} matches`
              }
            </span>
            {filteredResults.length > 0 && filteredResults[0]?.final_score && (
              <span className="text-xs font-medium text-green-3">
                Top match: {Math.round(filteredResults[0].final_score * 100)}%
              </span>
            )}
          </div>
        )}

        {loading ? (
          <div className="bg-white rounded-xl border border-border-light p-16 text-center">
            <Loader2 className="w-7 h-7 text-green-2 animate-spin mx-auto mb-3" />
            <p className="text-oxford-blue/50 font-medium text-sm">Finding the best matches for you...</p>
            <p className="text-oxford-blue/25 text-xs mt-1">This usually takes a few seconds</p>
          </div>
        ) : error ? (
          <div className="bg-white rounded-xl border border-border-light p-16 text-center">
            <Briefcase className="w-8 h-8 text-oxford-blue/15 mx-auto mb-3" />
            <p className="text-oxford-blue/50 font-semibold text-sm mb-1">{error}</p>
            <p className="text-oxford-blue/25 text-xs mb-5">Try refreshing or updating your profile.</p>
            <div className="flex items-center justify-center gap-3">
              <button
                onClick={fetchData}
                className="px-5 py-2 bg-green-2 text-white rounded-lg font-semibold text-xs hover:bg-green-3 transition-all shadow-sm"
              >
                Try Again
              </button>
              <button
                onClick={onEditProfile}
                className="px-5 py-2 bg-white text-oxford-blue/60 border border-border-light rounded-lg font-semibold text-xs hover:bg-brand-gray transition-all"
              >
                Edit Profile
              </button>
            </div>
          </div>
        ) : filteredResults.length > 0 ? (
          filteredResults.map((item, index) => (
            <CandidateCard 
              key={item.uuid || index} 
              candidate={item} 
              rank={index + 1} 
              onSave={() => onSaveJob(item)}
              isSaved={isJobSaved(item.uuid)}
            />
          ))
        ) : results.length > 0 ? (
          <div className="bg-white rounded-xl border border-border-light p-12 text-center">
            <Search className="w-7 h-7 text-oxford-blue/15 mx-auto mb-3" />
            <p className="text-oxford-blue/50 font-semibold text-sm mb-1">No matches for this filter</p>
            <p className="text-oxford-blue/25 text-xs mb-4">Try adjusting your search or filters.</p>
            <button onClick={clearFilters} className="text-xs font-semibold text-green-2 hover:text-green-3 transition-colors">
              Clear all filters
            </button>
          </div>
        ) : (
          <div className="bg-white rounded-xl border border-border-light p-16 text-center">
            <Briefcase className="w-8 h-8 text-oxford-blue/15 mx-auto mb-3" />
            <p className="text-oxford-blue/50 font-semibold text-sm mb-1">No matches yet</p>
            <p className="text-oxford-blue/25 text-xs">We're working on finding the right opportunities for you.</p>
          </div>
        )}
      </div>
    </div>
  );
};

export default RecommendationsView;
