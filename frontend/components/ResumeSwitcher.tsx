"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { FileText, ChevronDown, Check, RefreshCw } from "lucide-react";
import {
  fetchUploadedResumes,
  switchActiveResume,
  getUserSessionId,
  ResumeListResponse,
} from "@/lib/api";

export default function ResumeSwitcher() {
  const pathname = usePathname();
  const [data, setData] = useState<ResumeListResponse>({
    total_count: 0,
    active_resume_id: null,
    resumes: [],
  });
  const [open, setOpen] = useState(false);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const loadList = async () => {
    try {
      const res = await fetchUploadedResumes(getUserSessionId());
      setData(res);
    } catch {
      // Ignore transient errors
    }
  };

  useEffect(() => {
    loadList();
  }, [pathname]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleSelect = async (resumeId: string) => {
    if (resumeId === data.active_resume_id) {
      setOpen(false);
      return;
    }
    setSwitchingId(resumeId);
    try {
      const res = await switchActiveResume(resumeId, getUserSessionId());
      if (typeof window !== "undefined") {
        localStorage.setItem("career_copilot_filename", res.filename);
        localStorage.removeItem("career_copilot_raw_text");
      }
      setOpen(false);
      window.location.reload();
    } catch {
      setSwitchingId(null);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => {
          loadList();
          setOpen((v) => !v);
        }}
        title="View and switch between your uploaded resumes"
        className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-white hover:bg-slate-50 border border-slate-200 text-xs font-medium text-slate-700 transition-colors cursor-pointer"
      >
        <FileText className="w-3.5 h-3.5 text-slate-500" />
        <span>Resumes ({data.total_count})</span>
        <ChevronDown className="w-3 h-3 text-slate-400" />
      </button>

      {open && (
        <div className="absolute right-0 mt-1.5 w-72 bg-white rounded-xl border border-slate-200 shadow-lg z-50 overflow-hidden">
          <div className="px-3.5 py-2.5 border-b border-slate-100 bg-slate-50/70 flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-800">
              Uploaded Resumes ({data.total_count})
            </span>
            <span className="text-[11px] text-slate-500">Click to switch</span>
          </div>

          {data.resumes.length === 0 ? (
            <div className="p-4 text-xs text-slate-500 text-center">
              No resumes uploaded yet. Upload one on Auto Co-Pilot, Resume Review, or Interview Practice.
            </div>
          ) : (
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
              {data.resumes.map((r) => {
                const isActive = r.id === data.active_resume_id;
                const isSwitching = switchingId === r.id;
                return (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => handleSelect(r.id)}
                    disabled={switchingId !== null}
                    className={`w-full text-left px-3.5 py-2.5 flex items-start justify-between gap-2 transition-colors cursor-pointer ${
                      isActive ? "bg-slate-50" : "hover:bg-slate-50/70"
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900 truncate">
                        {r.filename}
                      </p>
                      <p className="text-[11px] text-slate-500 truncate">
                        {r.candidate_name} • ATS {r.ats_score}%
                      </p>
                    </div>
                    <div className="shrink-0 mt-0.5">
                      {isSwitching ? (
                        <RefreshCw className="w-3.5 h-3.5 text-slate-600 animate-spin" />
                      ) : isActive ? (
                        <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold">
                          <Check className="w-3 h-3" />
                          Active
                        </span>
                      ) : null}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
