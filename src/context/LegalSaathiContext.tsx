'use client';

import React, { createContext, useContext, useState, useEffect } from 'react';
import {
  LegalCase,
  ChatMessage,
  EvidenceItem,
  EvidenceStatus,
  StatutorySource,
  LegalNoticeDraft,
  RTIDraft,
  EFIRDraft,
  FactVerificationStatus,
  MissingInfoQuestion,
  CollectiveActionStatus,
  UserConsentRecord,
  TimelineEvent
} from '../lib/types';
import {
  INITIAL_CASES,
  INITIAL_CHAT_MESSAGES,
  MISSING_INFO_QUESTIONS,
  DEFAULT_USER_CONSENTS
} from '../lib/mock-data';
import {
  SupportedLanguage,
  TranslationDictionary,
  TRANSLATIONS,
  LANGUAGE_CODES,
  getTranslations
} from '../lib/i18n/translations';
import { legalSaathiApi, transformBackendChatResponse } from '../lib/api';

interface LegalSaathiContextType {
  cases: LegalCase[];
  activeCaseId: string;
  activeCase: LegalCase | undefined;
  setActiveCaseId: (id: string) => void;
  chatMessages: ChatMessage[];
  addChatMessage: (text: string) => void;
  caseMessages: Record<string, ChatMessage[]>;
  sendCaseMessage: (caseId: string, text: string) => Promise<ChatMessage | null>;
  clearCaseMessages: (caseId: string) => void;
  language: SupportedLanguage;
  setLanguage: (lang: SupportedLanguage) => void;
  t: TranslationDictionary;
  isAnalyzing: boolean;
  pendingProblem: string;
  setPendingProblem: (text: string) => void;
  darkMode: boolean;
  toggleDarkMode: () => void;
  createCaseFromProblem: (problem: string, customDetails?: Partial<LegalCase>) => string;
  updateEvidenceStatus: (caseId: string, evidenceId: string, status: EvidenceStatus) => void;
  addEvidenceItem: (caseId: string, item: Omit<EvidenceItem, 'id'>) => void;
  addLegalSourceToCase: (caseId: string, source: StatutorySource) => void;
  legalNoticeDrafts: Record<string, LegalNoticeDraft>;
  saveLegalNoticeDraft: (caseId: string, draft: LegalNoticeDraft) => void;
  rtiDrafts: Record<string, RTIDraft>;
  saveRTIDraft: (caseId: string, draft: RTIDraft) => void;
  efirDrafts: Record<string, EFIRDraft>;
  saveEFIRDraft: (caseId: string, draft: EFIRDraft) => void;
  // Phase 3 Extensions
  updateFactVerificationStatus: (caseId: string, factId: string, status: FactVerificationStatus) => void;
  resolveFactConflict: (caseId: string, factId: string, resolutionNote: string) => void;
  missingInfoQuestions: Record<string, MissingInfoQuestion[]>;
  answerMissingInfoQuestion: (caseId: string, questionId: string, answer: string) => void;
  skipMissingInfoQuestion: (caseId: string, questionId: string) => void;
  userConsents: Record<string, UserConsentRecord>;
  updateCollectiveActionConsent: (caseId: string, status: CollectiveActionStatus) => void;
  updateDataUsageConsent: (caseId: string, category: string, status: 'PRIVATE' | 'SHARED_WITH_CONSENT' | 'NOT_SHARED') => void;
  addTimelineEvent: (caseId: string, event: Omit<TimelineEvent, 'id'>) => void;
  updateTimelineEvent: (caseId: string, eventId: string, updates: Partial<TimelineEvent>) => void;
  userNotes: Record<string, string[]>;
  addUserNote: (caseId: string, note: string) => void;
  isUsingSampleData: boolean;
  clearSampleCases: () => void;
  uploadEvidenceDocument: (caseId: string, file: File, title?: string, category?: string) => Promise<boolean>;
}

const LegalSaathiContext = createContext<LegalSaathiContextType | undefined>(undefined);

export function LegalSaathiProvider({ children }: { children: React.ReactNode }) {
  const [cases, setCases] = useState<LegalCase[]>(INITIAL_CASES);
  const [isUsingSampleData, setIsUsingSampleData] = useState<boolean>(true);
  const [activeCaseId, setActiveCaseId] = useState<string>('LS-2026-0042');
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>(INITIAL_CHAT_MESSAGES);
  const [isAnalyzing, setIsAnalyzing] = useState<boolean>(false);
  const [pendingProblem, setPendingProblem] = useState<string>('');
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      return document.documentElement.classList.contains('dark');
    }
    return false;
  });

  const [language, setLanguageState] = useState<SupportedLanguage>(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('legal_saathi_lang');
      if (saved && saved in TRANSLATIONS) return saved as SupportedLanguage;
    }
    return 'English';
  });

  const setLanguage = (lang: SupportedLanguage) => {
    setLanguageState(lang);
    if (typeof window !== 'undefined') {
      localStorage.setItem('legal_saathi_lang', lang);
    }
  };

  const t = getTranslations(language);

  // Case-isolated conversation histories
  const [caseMessages, setCaseMessages] = useState<Record<string, ChatMessage[]>>({
    'LS-2026-0042': INITIAL_CHAT_MESSAGES,
    'LS-2026-0038': [
      {
        id: 'init-builder-msg',
        sender: 'assistant',
        timestamp: 'Today',
        text: 'Welcome to matter LS-2026-0038 concerning Builder Delay & RERA Compensation. How can I assist you with your statutory delayed-possession claim?',
        structured: {
          whatIUnderstand: 'Promoter delayed possession of residential apartment by 18 months beyond promised date in Builder-Buyer Agreement (BBA).',
          informationINeed: ['Builder-Buyer Agreement with milestone date', 'Payment transaction receipts'],
          evidenceStrength: { score: 85, level: 'STRONG', summary: 'BBA and payment receipts provide strong statutory standing under Section 18 of RERA.' },
          whyThisMayApply: 'Section 18 of RERA 2016 entitles allottees to claim monthly delayed-possession interest or a full refund.',
          legalSource: {
            act: 'Real Estate (Regulation and Development) Act, 2016',
            section: 'Section 18',
            summary: 'Return of amount and compensation for delay in handing over possession.'
          },
          whatYouCanDoNext: {
            suggestion: 'Issue a formal Section 18 Statutory Demand Notice to the promoter.',
            actionLabel: 'Draft Statutory Notice'
          }
        }
      }
    ]
  });

  const [legalNoticeDrafts, setLegalNoticeDrafts] = useState<Record<string, LegalNoticeDraft>>({});
  const [rtiDrafts, setRtiDrafts] = useState<Record<string, RTIDraft>>({});
  const [efirDrafts, setEfirDrafts] = useState<Record<string, EFIRDraft>>({});

  const [missingInfoQuestions, setMissingInfoQuestions] = useState<Record<string, MissingInfoQuestion[]>>(MISSING_INFO_QUESTIONS);
  const [userConsents, setUserConsents] = useState<Record<string, UserConsentRecord>>(DEFAULT_USER_CONSENTS);
  const [userNotes, setUserNotes] = useState<Record<string, string[]>>({
    'LS-2026-0042': [
      'Landlord did not reply to WhatsApp message sent on 12 January 2026.',
      'Spoke with residential building security supervisor on 15 Jan who confirmed apartment was vacated in clean condition.'
    ],
    'LS-2026-0038': [
      'Met with 5 fellow tower allottees; all received identical escalation demand letters without architectural justification.'
    ]
  });

  useEffect(() => {
    if (typeof window !== 'undefined') {
      if (darkMode) {
        document.documentElement.classList.add('dark');
      } else {
        document.documentElement.classList.remove('dark');
      }
    }
  }, [darkMode]);

  const toggleDarkMode = () => {
    setDarkMode((prev) => !prev);
  };

  const syncEvidenceToBackend = (caseId: string, updatedList: EvidenceItem[]) => {
    const mapStatus = (s: EvidenceStatus) =>
      s === 'VERIFIED' ? 'verified' : s === 'COLLECTED' ? 'collected' : 'needed';
    legalSaathiApi
      .updateCase(caseId, {
        evidence: updatedList.map((e) => ({
          evidence_id: e.id,
          type: e.category || 'document',
          description: e.name,
          status: mapStatus(e.status),
        })),
      })
      .catch(() => {});
  };

  const updateEvidenceStatus = (caseId: string, evidenceId: string, status: EvidenceStatus) => {
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        const updatedList = c.evidenceList.map((e) => {
          if (e.id !== evidenceId) return e;
          return {
            ...e,
            status,
            statusLabel:
              status === 'VERIFIED' || status === 'COLLECTED'
                ? 'Verified • Collected'
                : status === 'MISSING'
                ? 'Missing'
                : status === 'NOT_APPLICABLE'
                ? 'Not Applicable'
                : 'Review Needed'
          };
        });
        const collectedCount = updatedList.filter(
          (e) => e.status === 'VERIFIED' || e.status === 'COLLECTED'
        ).length;
        syncEvidenceToBackend(caseId, updatedList);
        return {
          ...c,
          evidenceList: updatedList,
          collectedEvidenceCount: collectedCount,
          updatedAt: 'Just now'
        };
      })
    );
  };

  const addEvidenceItem = (caseId: string, item: Omit<EvidenceItem, 'id'>) => {
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        const newItem: EvidenceItem = {
          ...item,
          id: `e-${Date.now()}`
        };
        const updatedList = [...c.evidenceList, newItem];
        const collectedCount = updatedList.filter(
          (e) => e.status === 'VERIFIED' || e.status === 'COLLECTED'
        ).length;
        syncEvidenceToBackend(caseId, updatedList);
        return {
          ...c,
          evidenceList: updatedList,
          totalEvidenceCount: updatedList.length,
          collectedEvidenceCount: collectedCount,
          updatedAt: 'Just now'
        };
      })
    );
  };

  const addLegalSourceToCase = (caseId: string, source: StatutorySource) => {
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        if (c.legalSources.some((s) => s.id === source.id)) return c;
        return {
          ...c,
          legalSources: [...c.legalSources, source],
          updatedAt: 'Just now'
        };
      })
    );
  };

  const saveLegalNoticeDraft = (caseId: string, draft: LegalNoticeDraft) => {
    const savedAt = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const nextDraft = { ...draft, lastSaved: savedAt };
    setLegalNoticeDrafts((prev) => ({
      ...prev,
      [caseId]: nextDraft
    }));
    if (typeof window !== 'undefined') {
      try {
        localStorage.setItem(`ls_notice_draft_${caseId}`, JSON.stringify(nextDraft));
      } catch {}
    }
    legalSaathiApi
      .saveCaseDraft(caseId, {
        draft_id: `draft_notice_${caseId}`,
        action_type: 'notice',
        title: `Legal Notice - ${draft.recipientName}`,
        content: draft.fullDocumentText || draft.factsSummary,
        metadata: { structured_draft: nextDraft }
      })
      .catch(() => {});
  };

  const saveRTIDraft = (caseId: string, draft: RTIDraft) => {
    const savedAt = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const nextDraft = { ...draft, lastSaved: savedAt };
    setRtiDrafts((prev) => ({
      ...prev,
      [caseId]: nextDraft
    }));
    if (typeof window !== 'undefined') {
      try {
        localStorage.setItem(`ls_rti_draft_${caseId}`, JSON.stringify(nextDraft));
      } catch {}
    }
    legalSaathiApi
      .saveCaseDraft(caseId, {
        draft_id: `draft_rti_${caseId}`,
        action_type: 'rti',
        title: `RTI Application - ${draft.authorityName}`,
        content: draft.subject,
        metadata: { structured_draft: nextDraft }
      })
      .catch(() => {});
  };

  const saveEFIRDraft = (caseId: string, draft: EFIRDraft) => {
    const savedAt = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const nextDraft = { ...draft, lastSaved: savedAt };
    setEfirDrafts((prev) => ({
      ...prev,
      [caseId]: nextDraft
    }));
    if (typeof window !== 'undefined') {
      try {
        localStorage.setItem(`ls_efir_draft_${caseId}`, JSON.stringify(nextDraft));
      } catch {}
    }
    legalSaathiApi
      .saveCaseDraft(caseId, {
        draft_id: `draft_efir_${caseId}`,
        action_type: 'efir',
        title: `e-FIR Dossier - ${draft.incidentType}`,
        content: draft.incidentNarrative,
        metadata: { structured_draft: nextDraft }
      })
      .catch(() => {});
  };

  // Fetch real persisted cases from backend on mount
  useEffect(() => {
    let isMounted = true;
    legalSaathiApi.getCases().then((persistedCases) => {
      if (isMounted && persistedCases && persistedCases.length > 0) {
        setCases(persistedCases);
        setIsUsingSampleData(false);
        setActiveCaseId(persistedCases[0].id);
      }
    }).catch(() => {});
    return () => { isMounted = false; };
  }, []);

  // Hydrate persisted drafts for active case (Backend -> localStorage fallback)
  useEffect(() => {
    if (!activeCaseId) return;
    let isMounted = true;
    queueMicrotask(() => {
      if (!isMounted || typeof window === 'undefined') return;
      try {
        const cachedNotice = localStorage.getItem(`ls_notice_draft_${activeCaseId}`);
        if (cachedNotice) {
          const parsed = JSON.parse(cachedNotice);
          setLegalNoticeDrafts((prev) => (prev[activeCaseId] ? prev : { ...prev, [activeCaseId]: parsed }));
        }
        const cachedRti = localStorage.getItem(`ls_rti_draft_${activeCaseId}`);
        if (cachedRti) {
          const parsed = JSON.parse(cachedRti);
          setRtiDrafts((prev) => (prev[activeCaseId] ? prev : { ...prev, [activeCaseId]: parsed }));
        }
        const cachedEfir = localStorage.getItem(`ls_efir_draft_${activeCaseId}`);
        if (cachedEfir) {
          const parsed = JSON.parse(cachedEfir);
          setEfirDrafts((prev) => (prev[activeCaseId] ? prev : { ...prev, [activeCaseId]: parsed }));
        }
        const cachedNotes = localStorage.getItem(`ls_user_notes_${activeCaseId}`);
        if (cachedNotes) {
          const parsed = JSON.parse(cachedNotes);
          setUserNotes((prev) => (prev[activeCaseId] ? prev : { ...prev, [activeCaseId]: parsed }));
        }
      } catch {}
    });
    legalSaathiApi.getCaseDrafts(activeCaseId).then((drafts) => {
      if (!isMounted || !drafts.length) return;
      for (const d of drafts) {
        const structured = d.metadata?.structured_draft;
        if (d.action_type === 'notice' && structured) {
          setLegalNoticeDrafts((prev) => ({ ...prev, [activeCaseId]: structured as LegalNoticeDraft }));
        } else if (d.action_type === 'rti' && structured) {
          setRtiDrafts((prev) => ({ ...prev, [activeCaseId]: structured as RTIDraft }));
        } else if (d.action_type === 'efir' && structured) {
          setEfirDrafts((prev) => ({ ...prev, [activeCaseId]: structured as EFIRDraft }));
        }
      }
    }).catch(() => {});
    return () => { isMounted = false; };
  }, [activeCaseId]);

  const activeCase = cases.find((c) => c.id === activeCaseId) || cases[0];

  const createCaseFromProblem = (problem: string, customDetails?: Partial<LegalCase>): string => {
    const tempId = `LS-${Date.now().toString().slice(-6)}`;
    const newCase: LegalCase = {
      id: tempId,
      title: customDetails?.title || (problem.slice(0, 42) + (problem.length > 42 ? '...' : '')),
      category: customDetails?.category || 'Civil & Statutory Rights',
      jurisdiction: customDetails?.jurisdiction || 'General Indian Civil Jurisdiction',
      claimAmount: customDetails?.claimAmount,
      status: customDetails?.status || 'UNDERSTANDING',
      currentStage: customDetails?.currentStage || 'UNDERSTAND',
      summary: customDetails?.summary || problem,
      citizenStatement: customDetails?.citizenStatement || problem,
      createdAt: new Date().toISOString().split('T')[0],
      updatedAt: 'Just now',
      totalEvidenceCount: 3,
      collectedEvidenceCount: 1,
      keyFacts: [
        {
          id: `f-${Date.now()}`,
          statement: customDetails?.summary || problem,
          category: 'Citizen Initial Account',
          confidence: 'MEDIUM',
          source: 'CITIZEN_ACCOUNT'
        }
      ],
      evidenceList: [
        {
          id: `e-${Date.now()}`,
          name: 'Primary Statement & Correspondence Record',
          category: 'Communication',
          status: 'REVIEW_NEEDED',
          statusLabel: 'Review Needed'
        }
      ],
      legalSources: [],
      timeline: [
        {
          id: `t-${Date.now()}`,
          date: 'Today',
          title: 'Citizen Inquiry Logged',
          description: 'Consultation initiated with Legal Saathi AI.',
          stage: 'ASK',
          completed: true
        }
      ],
      nextStep: {
        id: `ns-${Date.now()}`,
        title: 'Review Legal Clarifications with Legal Saathi',
        description: 'Provide supporting documents or clarify incident dates to establish your statutory footing.',
        dueDate: 'Within 7 days',
        actionText: 'Continue in Assistant',
        actionUrl: `/chat`,
        urgency: 'HIGH'
      }
    };

    setCases((prev) => [newCase, ...prev.filter((c) => c.id !== tempId)]);
    setActiveCaseId(tempId);

    // Asynchronously persist to Supabase PostgreSQL via backend API
    legalSaathiApi.createCase(problem, customDetails).then((persistedCase) => {
      setCases((prev) => [persistedCase, ...prev.filter((c) => c.id !== tempId && c.id !== persistedCase.id)]);
      setActiveCaseId(persistedCase.id);
    }).catch((err) => {
      console.warn('Backend case creation offline/failed, using local draft:', err);
    });

    return tempId;
  };

  const sendCaseMessage = async (caseId: string, text: string): Promise<ChatMessage | null> => {
    const userMsg: ChatMessage = {
      id: `usr-${Date.now()}`,
      sender: 'user',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      text
    };

    setCaseMessages((prev) => ({
      ...prev,
      [caseId]: [...(prev[caseId] || []), userMsg]
    }));
    setIsAnalyzing(true);

    try {
      const langCode = LANGUAGE_CODES[language] || 'en';
      const res = await legalSaathiApi.sendChat(text, caseId, langCode);
      const structuredReply = transformBackendChatResponse(res, text);

      const assistantMsg: ChatMessage = {
        id: `asst-${Date.now()}`,
        sender: 'assistant',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        text: res.answer,
        structured: structuredReply
      };

      setCaseMessages((prev) => ({
        ...prev,
        [caseId]: [...(prev[caseId] || []), assistantMsg]
      }));

      // Also sync to global chatMessages if it's the active case
      if (caseId === activeCaseId) {
        setChatMessages((prev) => [...prev, userMsg, assistantMsg]);
      }
      return assistantMsg;
    } catch (err: any) {
      const errorMsg: ChatMessage = {
        id: `asst-err-${Date.now()}`,
        sender: 'assistant',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        text: `⚠️ ${err?.message || 'Unable to connect to the Legal Saathi legal intelligence backend. Please verify your connection or ensure the backend service is running on port 8000.'}`,
        isError: true
      };

      setCaseMessages((prev) => ({
        ...prev,
        [caseId]: [...(prev[caseId] || []), errorMsg]
      }));
      if (caseId === activeCaseId) {
        setChatMessages((prev) => [...prev, userMsg, errorMsg]);
      }
      return errorMsg;
    } finally {
      setIsAnalyzing(false);
    }
  };

  const clearCaseMessages = (caseId: string) => {
    setCaseMessages((prev) => ({
      ...prev,
      [caseId]: [
        {
          id: `m-init-${caseId}-${Date.now()}`,
          sender: 'assistant',
          text: `Hello! I'm your Legal Saathi Assistant for matter ${caseId}. I am grounded in Indian law and the specific facts recorded in this docket. How can I assist you with this legal matter today?`,
          timestamp: 'Just now'
        }
      ]
    }));
  };

  const addChatMessage = async (text: string) => {
    await sendCaseMessage(activeCaseId, text);
  };

  const updateFactVerificationStatus = (
    caseId: string,
    factId: string,
    status: FactVerificationStatus
  ) => {
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        const updatedFacts = c.keyFacts.map((f) => {
          if (f.id !== factId) return f;
          return {
            ...f,
            verificationStatus: status
          };
        });
        return {
          ...c,
          keyFacts: updatedFacts,
          updatedAt: 'Just now'
        };
      })
    );
  };

  const resolveFactConflict = (
    caseId: string,
    factId: string,
    resolutionNote: string
  ) => {
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        const updatedFacts = c.keyFacts.map((f) => {
          if (f.id !== factId) return f;
          return {
            ...f,
            verificationStatus: 'SUPPORTED' as FactVerificationStatus,
            statement: `${f.statement} (Resolved: ${resolutionNote})`,
            conflictDetails: undefined
          };
        });
        return {
          ...c,
          keyFacts: updatedFacts,
          updatedAt: 'Just now'
        };
      })
    );
  };

  const answerMissingInfoQuestion = (
    caseId: string,
    questionId: string,
    answer: string
  ) => {
    setMissingInfoQuestions((prev) => {
      const caseQuestions = prev[caseId] || [];
      const updated = caseQuestions.map((q) => {
        if (q.id !== questionId) return q;
        return {
          ...q,
          answered: true,
          answerValue: answer,
          skipped: false
        };
      });
      return {
        ...prev,
        [caseId]: updated
      };
    });
  };

  const skipMissingInfoQuestion = (caseId: string, questionId: string) => {
    setMissingInfoQuestions((prev) => {
      const caseQuestions = prev[caseId] || [];
      const updated = caseQuestions.map((q) => {
        if (q.id !== questionId) return q;
        return {
          ...q,
          skipped: true
        };
      });
      return {
        ...prev,
        [caseId]: updated
      };
    });
  };

  const updateCollectiveActionConsent = (
    caseId: string,
    status: CollectiveActionStatus
  ) => {
    const isConsented = status !== 'NOT_PARTICIPATING';
    legalSaathiApi.submitIncidentConsent(caseId, isConsented).catch(() => {});
    legalSaathiApi.updateCase(caseId, { consent_status: isConsented ? 'granted' : 'pending' }).catch(() => {});
    setUserConsents((prev) => {
      const current = prev[caseId] || {
        caseId,
        dataCategoriesStored: ['Case Facts', 'Evidence Records'],
        howDataUsed: [],
        collectiveActionStatus: 'NOT_PARTICIPATING'
      };
      return {
        ...prev,
        [caseId]: {
          ...current,
          collectiveActionStatus: status,
          consentedAt: new Date().toLocaleDateString('en-IN', {
            day: 'numeric',
            month: 'short',
            year: 'numeric'
          })
        }
      };
    });
  };

  const updateDataUsageConsent = (
    caseId: string,
    category: string,
    status: 'PRIVATE' | 'SHARED_WITH_CONSENT' | 'NOT_SHARED'
  ) => {
    setUserConsents((prev) => {
      const current = prev[caseId];
      if (!current) return prev;
      const updatedHowDataUsed = current.howDataUsed.map((item) => {
        if (item.category === category) {
          return { ...item, status };
        }
        return item;
      });
      return {
        ...prev,
        [caseId]: {
          ...current,
          howDataUsed: updatedHowDataUsed
        }
      };
    });
  };

  const syncEntitiesToBackend = (caseId: string, entitiesPatch: Record<string, unknown>) => {
    legalSaathiApi.updateCase(caseId, { entities: entitiesPatch }).catch(() => {});
  };

  const clearSampleCases = () => {
    setCases((prev) => prev.filter((c) => !INITIAL_CASES.some((s) => s.id === c.id)));
    setIsUsingSampleData(false);
  };

  const uploadEvidenceDocument = async (
    caseId: string,
    file: File,
    title?: string,
    category: string = 'document'
  ): Promise<boolean> => {
    const updatedCase = await legalSaathiApi.uploadCaseEvidence(caseId, file, title, category);
    if (!updatedCase) return false;
    setCases((prev) => prev.map((c) => (c.id === caseId ? updatedCase : c)));
    return true;
  };

  const addTimelineEvent = (caseId: string, event: Omit<TimelineEvent, 'id'>) => {
    const newId = `t-${Date.now()}`;
    const newEvent: TimelineEvent = {
      ...event,
      id: newId
    };
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        const nextTimeline = [newEvent, ...c.timeline];
        syncEntitiesToBackend(caseId, { timeline: nextTimeline });
        return {
          ...c,
          timeline: nextTimeline,
          updatedAt: 'Just now'
        };
      })
    );
  };

  const updateTimelineEvent = (
    caseId: string,
    eventId: string,
    updates: Partial<TimelineEvent>
  ) => {
    setCases((prevCases) =>
      prevCases.map((c) => {
        if (c.id !== caseId) return c;
        const updatedTimeline = c.timeline.map((evt) => {
          if (evt.id !== eventId) return evt;
          return { ...evt, ...updates };
        });
        syncEntitiesToBackend(caseId, { timeline: updatedTimeline });
        return {
          ...c,
          timeline: updatedTimeline,
          updatedAt: 'Just now'
        };
      })
    );
  };

  const addUserNote = (caseId: string, note: string) => {
    setUserNotes((prev) => {
      const nextNotes = [note, ...(prev[caseId] || [])];
      if (typeof window !== 'undefined') {
        try {
          localStorage.setItem(`ls_user_notes_${caseId}`, JSON.stringify(nextNotes));
        } catch {}
      }
      syncEntitiesToBackend(caseId, { user_notes: nextNotes });
      return {
        ...prev,
        [caseId]: nextNotes
      };
    });
  };

  return (
    <LegalSaathiContext.Provider
      value={{
        cases,
        activeCaseId,
        activeCase,
        setActiveCaseId,
        chatMessages,
        addChatMessage,
        caseMessages,
        sendCaseMessage,
        clearCaseMessages,
        language,
        setLanguage,
        t,
        isAnalyzing,
        pendingProblem,
        setPendingProblem,
        darkMode,
        toggleDarkMode,
        createCaseFromProblem,
        updateEvidenceStatus,
        addEvidenceItem,
        addLegalSourceToCase,
        legalNoticeDrafts,
        saveLegalNoticeDraft,
        rtiDrafts,
        saveRTIDraft,
        efirDrafts,
        saveEFIRDraft,
        // Phase 3
        updateFactVerificationStatus,
        resolveFactConflict,
        missingInfoQuestions,
        answerMissingInfoQuestion,
        skipMissingInfoQuestion,
        userConsents,
        updateCollectiveActionConsent,
        updateDataUsageConsent,
        addTimelineEvent,
        updateTimelineEvent,
        userNotes,
        addUserNote,
        isUsingSampleData,
        clearSampleCases,
        uploadEvidenceDocument
      }}
    >
      {children}
    </LegalSaathiContext.Provider>
  );
}

export function useLegalSaathi() {
  const context = useContext(LegalSaathiContext);
  if (!context) {
    throw new Error('useLegalSaathi must be used within a LegalSaathiProvider');
  }
  return context;
}
