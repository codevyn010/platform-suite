import React, { useState } from 'react';
import { 
  Briefcase, HeartHandshake,
  ShieldCheck, Star, AlertCircle,
  BarChart3, Zap, ChevronDown, ChevronUp, MapPin, Bookmark, ExternalLink
} from 'lucide-react';

const CandidateCard = ({ candidate, rank, onSave, isSaved }) => {
  const [expanded, setExpanded] = useState(false);

  const scoreBreakdown = candidate.score_breakdown || {};
  const { 
    total_skill_utility = 0, 
    preference_score = 0, 
    demand_score = 0, 
    skill_components = { ess: 0, opt: 0 } 
  } = scoreBreakdown;

  const matchPercent = ((candidate.final_score || 0) * 100).toFixed(0);
  const essentialCount = (candidate.essential_matched || []).length;
  const optionalCount = (candidate.optional_matched || []).length;
  const gapsCount = (candidate.gaps_missing || []).length;

  const handleSaveClick = (e) => {
    e.stopPropagation();
    if (onSave) onSave();
  };

  return (
    <div className="bg-white border border-border-light rounded-xl overflow-hidden hover:shadow-sm transition-all duration-200">
      {/* ── Compact Row — Always Visible ── */}
      <div 
        className="flex items-center gap-4 px-5 py-4 cursor-pointer"
        onClick={() => setExpanded(!expanded)}
      >
        {/* Rank */}
        <div className="w-8 h-8 bg-oxford-blue rounded-lg flex items-center justify-center flex-shrink-0">
          <span className="text-xs font-bold text-white">{rank}</span>
        </div>

        {/* Title + Location */}
        <div className="flex-1 min-w-0">
          <h3 className="text-sm font-bold text-oxford-blue truncate">
            {candidate.display_name}
          </h3>
          <div className="flex items-center gap-3 mt-0.5">
            {candidate.location && (
              <span className="flex items-center gap-1 text-[11px] text-oxford-blue/35 font-medium">
                <MapPin className="w-3 h-3" />
                {candidate.location}
              </span>
            )}
            {candidate.contract_type && (
              <span className="text-[10px] text-oxford-blue/30 font-medium px-2 py-0.5 bg-brand-gray rounded-full">
                {candidate.contract_type.replace(/_/g, ' ')}
              </span>
            )}
          </div>
        </div>

        {/* Quick Stats */}
        <div className="hidden sm:flex items-center gap-4">
          <MiniStat label="Essential" value={essentialCount} color="text-green-2" />
          <MiniStat label="Optional" value={optionalCount} color="text-green-3/60" />
          <MiniStat label="Gaps" value={gapsCount} color="text-oxford-blue/25" />
        </div>

        {/* Match Score */}
        <div className="text-right">
          <div className="text-xl font-black text-green-2 leading-none">{matchPercent}%</div>
          <p className="text-[9px] font-semibold text-green-3 uppercase tracking-wider">match</p>
        </div>

        {/* Bookmark */}
        {onSave && (
          <button
            onClick={handleSaveClick}
            className={`p-1.5 rounded-lg transition-all ${
              isSaved 
                ? 'text-green-2 bg-soft-green' 
                : 'text-oxford-blue/15 hover:text-oxford-blue/40 hover:bg-brand-gray'
            }`}
            title={isSaved ? 'Saved' : 'Save job'}
          >
            <Bookmark className={`w-4 h-4 ${isSaved ? 'fill-current' : ''}`} />
          </button>
        )}

        {/* Expand Arrow */}
        <div className="text-oxford-blue/20">
          {expanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </div>
      </div>

      {/* ── Expanded Details ── */}
      {expanded && (
        <div className="border-t border-border-light px-5 py-5 bg-brand-gray/30">
          {/* Job Skills Overview */}
          {(candidate.essential_skills?.length > 0 || candidate.optional_skills?.length > 0) && (
            <div className="mb-5 pb-5 border-b border-border-light">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {candidate.essential_skills?.length > 0 && (
                  <div>
                    <p className="text-[10px] font-bold text-oxford-blue/40 uppercase tracking-wider mb-2 flex items-center gap-1">
                      <Briefcase size={10} /> Required Skills
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {candidate.essential_skills.map((skill, idx) => {
                        const isMatched = (candidate.essential_matched || []).some(s => s.toLowerCase() === skill.toLowerCase());
                        return (
                          <span key={idx} className={`px-2 py-1 rounded-lg text-[10px] font-semibold border ${
                            isMatched 
                              ? 'bg-soft-green text-green-3 border-green-2/20' 
                              : 'bg-white text-oxford-blue/40 border-border-light'
                          }`}>
                            {isMatched && <span className="mr-0.5">✓</span>}
                            {skill}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}
                {candidate.optional_skills?.length > 0 && (
                  <div>
                    <p className="text-[10px] font-bold text-oxford-blue/40 uppercase tracking-wider mb-2 flex items-center gap-1">
                      <Star size={10} /> Nice to Have
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {candidate.optional_skills.map((skill, idx) => {
                        const isMatched = (candidate.optional_matched || []).some(s => s.toLowerCase() === skill.toLowerCase());
                        return (
                          <span key={idx} className={`px-2 py-1 rounded-lg text-[10px] font-semibold border ${
                            isMatched 
                              ? 'bg-green-3/10 text-green-3/80 border-green-3/15' 
                              : 'bg-white text-oxford-blue/30 border-border-light'
                          }`}>
                            {isMatched && <span className="mr-0.5">✓</span>}
                            {skill}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            
            {/* LEFT: Your Match */}
            <div className="lg:col-span-7 space-y-4">
              {/* Segmented bar */}
              <div>
                <div className="flex justify-between items-center mb-1.5">
                  <p className="text-[10px] font-bold text-oxford-blue/30 uppercase tracking-wider">Your Skill Match</p>
                </div>
                <div className="h-2 w-full bg-white rounded-full flex overflow-hidden border border-border-light">
                  <div 
                    className="h-full bg-green-2 transition-all duration-700" 
                    style={{ width: `${((skill_components?.ess || 0) * 60)}%` }} 
                  />
                  <div 
                    className="h-full bg-green-3/40 transition-all duration-700" 
                    style={{ width: `${((skill_components?.opt || 0) * 30)}%` }} 
                  />
                  <div className="h-full bg-border-light flex-1" />
                </div>
              </div>
              
              {/* Skill tags */}
              <div className="grid grid-cols-3 gap-3">
                <SkillGroup
                  label="Matched"
                  icon={<ShieldCheck size={10} />}
                  skills={candidate.essential_matched || []}
                  tagClass="bg-soft-green text-green-3 border-green-2/20"
                  labelClass="text-green-3"
                />
                <SkillGroup
                  label="Bonus"
                  icon={<Star size={10} />}
                  skills={candidate.optional_matched || []}
                  tagClass="bg-green-3/5 text-green-3/70 border-green-3/10"
                  labelClass="text-green-3/60"
                />
                <SkillGroup
                  label="To Develop"
                  icon={<AlertCircle size={10} />}
                  skills={candidate.gaps_missing || []}
                  tagClass="bg-white text-oxford-blue/30 border-border-light"
                  labelClass="text-oxford-blue/30"
                />
              </div>
            </div>

            {/* RIGHT: Score Bars + View Job */}
            <div className="lg:col-span-5 flex flex-col justify-center space-y-4 lg:border-l lg:border-border-light lg:pl-6">
              <ScoreBar label="Preference Fit" val={preference_score} color="bg-green-2" icon={<HeartHandshake size={11}/>} />
              <ScoreBar label="Market Demand" val={demand_score} color="bg-oxford-blue" icon={<BarChart3 size={11}/>} />
              <ScoreBar label="Skill Utility" val={total_skill_utility} color="bg-green-3" icon={<Zap size={11}/>} />
              
              {candidate.job_url && (
                <a
                  href={candidate.job_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={(e) => e.stopPropagation()}
                  className="mt-2 w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-green-2 text-white rounded-xl font-semibold text-xs hover:bg-green-3 transition-all shadow-sm shadow-green-2/15"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  View Job Posting
                </a>
              )}
            </div>

          </div>
        </div>
      )}
    </div>
  );
};

const MiniStat = ({ label, value, color }) => (
  <div className="text-center">
    <div className={`text-sm font-bold ${color}`}>{value}</div>
    <p className="text-[9px] text-oxford-blue/25 font-medium uppercase">{label}</p>
  </div>
);

const SkillGroup = ({ label, icon, skills, tagClass, labelClass }) => (
  <div className="space-y-1.5">
    <p className={`text-[9px] font-bold uppercase tracking-wider flex items-center gap-1 ${labelClass}`}>
      {icon} {label}
    </p>
    <div className="flex flex-wrap gap-1">
      {skills.length > 0 ? (
        skills.map((s, idx) => (
          <span key={idx} className={`px-1.5 py-0.5 rounded text-[9px] font-semibold border ${tagClass}`}>{s}</span>
        ))
      ) : (
        <span className="text-[9px] text-oxford-blue/20 italic font-medium">None</span>
      )}
    </div>
  </div>
);

const ScoreBar = ({ label, val, color, icon }) => (
  <div>
    <div className="flex justify-between items-center text-[10px] font-semibold text-oxford-blue/40 uppercase tracking-wider mb-1">
      <span className="flex items-center gap-1.5">{icon} {label}</span>
      <span className="text-oxford-blue/60 font-bold">{(val * 100).toFixed(0)}%</span>
    </div>
    <div className="h-1.5 w-full bg-white rounded-full overflow-hidden border border-border-light">
      <div 
        className={`h-full ${color} rounded-full transition-all duration-700 ease-out`} 
        style={{ width: `${val * 100}%` }} 
      />
    </div>
  </div>
);

export default CandidateCard;
