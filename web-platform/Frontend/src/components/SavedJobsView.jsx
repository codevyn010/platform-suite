import React from 'react';
import { Bookmark, Briefcase, MapPin, Trash2, ArrowRight } from 'lucide-react';

const SavedJobsView = ({ savedJobs, onRemoveJob, onViewJobs }) => {
  const formatDate = (dateStr) => {
    try {
      const d = new Date(dateStr);
      return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    } catch {
      return '';
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-5">
        <div>
          <h2 className="text-xl font-bold text-oxford-blue">Saved Jobs</h2>
          <p className="text-sm text-oxford-blue/35 font-medium mt-0.5">
            {savedJobs.length > 0
              ? `${savedJobs.length} job${savedJobs.length !== 1 ? 's' : ''} saved`
              : 'Jobs you bookmark will appear here'
            }
          </p>
        </div>
      </div>

      {savedJobs.length === 0 ? (
        <div className="bg-white rounded-xl border border-border-light p-16 text-center">
          <div className="w-14 h-14 bg-brand-gray rounded-2xl flex items-center justify-center mx-auto mb-4">
            <Bookmark className="w-7 h-7 text-oxford-blue/15" />
          </div>
          <p className="text-oxford-blue/50 font-semibold text-sm mb-1">No saved jobs yet</p>
          <p className="text-oxford-blue/25 text-xs mb-5">
            Browse your recommendations and click the bookmark icon to save jobs you're interested in.
          </p>
          <button
            onClick={onViewJobs}
            className="px-5 py-2.5 bg-green-2 text-white rounded-lg font-semibold text-xs hover:bg-green-3 transition-all shadow-sm flex items-center gap-2 mx-auto"
          >
            Browse Jobs
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      ) : (
        <div className="space-y-2">
          {savedJobs.map((job) => {
            const matchPercent = job.final_score ? Math.round(job.final_score * 100) : null;
            
            return (
              <div
                key={job.uuid}
                className="bg-white border border-border-light rounded-xl px-5 py-4 flex items-center gap-4 hover:shadow-sm transition-all group"
              >
                {/* Icon */}
                <div className="w-10 h-10 bg-soft-green rounded-xl flex items-center justify-center flex-shrink-0">
                  <Briefcase className="w-5 h-5 text-green-3" />
                </div>

                {/* Info */}
                <div className="flex-1 min-w-0">
                  <h3 className="text-sm font-bold text-oxford-blue truncate">
                    {job.display_name || job.opportunity_title}
                  </h3>
                  <div className="flex items-center gap-3 mt-0.5">
                    {job.location && (
                      <span className="flex items-center gap-1 text-[11px] text-oxford-blue/30 font-medium">
                        <MapPin className="w-3 h-3" />
                        {job.location}
                      </span>
                    )}
                    {job.contract_type && (
                      <span className="text-[10px] text-oxford-blue/25 font-medium px-2 py-0.5 bg-brand-gray rounded-full">
                        {job.contract_type.replace(/_/g, ' ')}
                      </span>
                    )}
                    {job.savedAt && (
                      <span className="text-[10px] text-oxford-blue/20 font-medium">
                        Saved {formatDate(job.savedAt)}
                      </span>
                    )}
                  </div>
                </div>

                {/* Match score */}
                {matchPercent && (
                  <div className="text-right hidden sm:block">
                    <div className="text-lg font-black text-green-2 leading-none">{matchPercent}%</div>
                    <p className="text-[9px] font-semibold text-green-3 uppercase tracking-wider">match</p>
                  </div>
                )}

                {/* Remove button */}
                <button
                  onClick={() => onRemoveJob(job.uuid)}
                  className="p-2 text-oxford-blue/15 hover:text-red-400 rounded-lg hover:bg-red-50 transition-all opacity-0 group-hover:opacity-100"
                  title="Remove from saved"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default SavedJobsView;
