import { useState, useRef, useEffect } from 'react';
import { MessageCircle, X, Send, Bot, User, Loader2, Clipboard, Check, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const API_Base = 'http://localhost:8000';

const RtspChatbot = ({ onRtspGenerated }) => {
    const { token } = useAuth();
    const [isOpen, setIsOpen] = useState(false);
    const [messages, setMessages] = useState([]);
    const [input, setInput] = useState('');
    const [loading, setLoading] = useState(false);
    const [copied, setCopied] = useState(false);
    const [generatedUrl, setGeneratedUrl] = useState(null);
    const bottomRef = useRef(null);
    const inputRef = useRef(null);

    // Auto-scroll to bottom when messages update
    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages, loading]);

    // Focus input when opened
    useEffect(() => {
        if (isOpen && messages.length === 0) {
            startConversation();
        }
        if (isOpen) {
            setTimeout(() => inputRef.current?.focus(), 100);
        }
    }, [isOpen]);

    const startConversation = async () => {
        const greeting = { role: 'user', content: 'Hello, I need help generating an RTSP URL.' };
        await sendToApi([greeting], greeting);
    };

    const sendToApi = async (conversationHistory, newUserMsg) => {
        setLoading(true);
        try {
            const currentToken = token || localStorage.getItem('token');
            const res = await fetch(`${API_Base}/rtsp/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    Authorization: `Bearer ${currentToken}`,
                },
                body: JSON.stringify({ messages: conversationHistory }),
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({ detail: 'Server error' }));
                throw new Error(err.detail || 'Failed to get response');
            }

            const data = await res.json();

            setMessages(prev => [
                ...prev,
                ...(newUserMsg ? [{ role: 'user', content: newUserMsg.content }] : []),
                { role: 'assistant', content: data.reply, rtsp_url: data.rtsp_url },
            ]);

            if (data.rtsp_url) {
                setGeneratedUrl(data.rtsp_url);
                onRtspGenerated?.(data.rtsp_url);
            }
        } catch (e) {
            setMessages(prev => [
                ...prev,
                ...(newUserMsg ? [{ role: 'user', content: newUserMsg.content }] : []),
                { role: 'assistant', content: `⚠️ ${e.message}`, isError: true },
            ]);
        } finally {
            setLoading(false);
        }
    };

    const handleSend = async () => {
        const text = input.trim();
        if (!text || loading) return;
        setInput('');

        const userMsg = { role: 'user', content: text };
        // Build full conversation for context
        const history = [
            ...messages.map(m => ({ role: m.role, content: m.content })),
            userMsg,
        ];
        await sendToApi(history, userMsg);
    };

    const handleKeyDown = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    };

    const handleCopy = (url) => {
        navigator.clipboard.writeText(url);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };

    const handleReset = () => {
        setMessages([]);
        setGeneratedUrl(null);
        setInput('');
        startConversation();
    };

    return (
        <>
            {/* Floating Trigger Button */}
            {!isOpen && (
                <button
                    onClick={() => setIsOpen(true)}
                    className="fixed bottom-8 right-8 z-50 flex items-center gap-2 px-4 py-3 rounded-2xl shadow-2xl font-semibold text-sm transition-all duration-300 hover:scale-105 active:scale-95"
                    style={{
                        background: 'linear-gradient(135deg, #2563eb 0%, #7c3aed 100%)',
                        boxShadow: '0 0 30px rgba(124, 58, 237, 0.5), 0 4px 20px rgba(0,0,0,0.4)',
                    }}
                    title="RTSP URL Assistant"
                >
                    <Sparkles size={16} className="text-yellow-300" />
                    <span>RTSP Assistant</span>
                    <Bot size={18} />
                </button>
            )}

            {/* Chat Panel */}
            {isOpen && (
                <div
                    className="fixed bottom-8 right-8 z-50 w-[380px] flex flex-col rounded-2xl overflow-hidden shadow-2xl"
                    style={{
                        height: '520px',
                        background: 'linear-gradient(180deg, #0f172a 0%, #1e1b4b 100%)',
                        border: '1px solid rgba(124, 58, 237, 0.4)',
                        boxShadow: '0 0 40px rgba(124, 58, 237, 0.3), 0 20px 60px rgba(0,0,0,0.6)',
                    }}
                >
                    {/* Header */}
                    <div
                        className="flex items-center justify-between px-4 py-3 shrink-0"
                        style={{ background: 'linear-gradient(135deg, #1e3a8a 0%, #4c1d95 100%)', borderBottom: '1px solid rgba(255,255,255,0.08)' }}
                    >
                        <div className="flex items-center gap-2">
                            <div className="p-1.5 rounded-lg" style={{ background: 'rgba(255,255,255,0.15)' }}>
                                <Bot size={16} className="text-blue-200" />
                            </div>
                            <div>
                                <p className="font-bold text-sm text-white">RTSP URL Assistant</p>
                                <p className="text-xs" style={{ color: 'rgba(196,181,253,0.8)' }}>Powered by GPT-4o-mini</p>
                            </div>
                        </div>
                        <div className="flex items-center gap-2">
                            {messages.length > 0 && (
                                <button
                                    onClick={handleReset}
                                    className="text-xs px-2 py-1 rounded text-purple-300 hover:text-white hover:bg-white/10 transition"
                                >
                                    Reset
                                </button>
                            )}
                            <button
                                onClick={() => setIsOpen(false)}
                                className="p-1.5 rounded-lg text-gray-400 hover:text-white hover:bg-white/10 transition"
                            >
                                <X size={16} />
                            </button>
                        </div>
                    </div>

                    {/* Messages */}
                    <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3" style={{ scrollbarWidth: 'thin', scrollbarColor: '#4c1d95 transparent' }}>
                        {messages.length === 0 && !loading && (
                            <div className="flex flex-col items-center justify-center h-full gap-3 text-center px-4">
                                <div className="p-3 rounded-2xl" style={{ background: 'rgba(124,58,237,0.2)', border: '1px solid rgba(124,58,237,0.3)' }}>
                                    <Sparkles size={28} className="text-purple-300" />
                                </div>
                                <p className="text-sm text-gray-300 font-medium">I'll help you generate your camera's RTSP URL</p>
                                <p className="text-xs text-gray-500">Starting conversation...</p>
                            </div>
                        )}

                        {messages.map((msg, i) => (
                            <div key={i} className={`flex items-start gap-2 ${msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>
                                {/* Avatar */}
                                <div
                                    className="shrink-0 w-7 h-7 rounded-full flex items-center justify-center mt-0.5"
                                    style={{
                                        background: msg.role === 'user'
                                            ? 'linear-gradient(135deg, #1d4ed8, #2563eb)'
                                            : 'linear-gradient(135deg, #7c3aed, #4c1d95)',
                                    }}
                                >
                                    {msg.role === 'user' ? <User size={13} /> : <Bot size={13} />}
                                </div>

                                {/* Bubble */}
                                <div
                                    className="max-w-[82%] px-3 py-2 rounded-2xl text-sm leading-relaxed"
                                    style={{
                                        background: msg.role === 'user'
                                            ? 'linear-gradient(135deg, #1e40af, #2563eb)'
                                            : msg.isError
                                                ? 'rgba(239,68,68,0.15)'
                                                : 'rgba(255,255,255,0.07)',
                                        border: msg.role === 'assistant'
                                            ? msg.isError ? '1px solid rgba(239,68,68,0.3)' : '1px solid rgba(255,255,255,0.08)'
                                            : 'none',
                                        borderRadius: msg.role === 'user' ? '18px 4px 18px 18px' : '4px 18px 18px 18px',
                                        color: msg.isError ? '#fca5a5' : 'rgba(255,255,255,0.9)',
                                    }}
                                >
                                    {msg.content}

                                    {/* RTSP URL highlight */}
                                    {msg.rtsp_url && (
                                        <div
                                            className="mt-2 p-2 rounded-lg flex items-center gap-2 text-xs font-mono break-all"
                                            style={{ background: 'rgba(16,185,129,0.15)', border: '1px solid rgba(16,185,129,0.3)', color: '#6ee7b7' }}
                                        >
                                            <span className="flex-1">{msg.rtsp_url}</span>
                                            <button
                                                onClick={() => handleCopy(msg.rtsp_url)}
                                                className="shrink-0 p-1 rounded hover:bg-green-900/40 transition"
                                                title="Copy URL"
                                            >
                                                {copied ? <Check size={12} className="text-green-400" /> : <Clipboard size={12} />}
                                            </button>
                                        </div>
                                    )}
                                </div>
                            </div>
                        ))}

                        {/* Loading indicator */}
                        {loading && (
                            <div className="flex items-center gap-2">
                                <div className="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                                    style={{ background: 'linear-gradient(135deg, #7c3aed, #4c1d95)' }}>
                                    <Bot size={13} />
                                </div>
                                <div className="px-3 py-2 rounded-xl flex items-center gap-2"
                                    style={{ background: 'rgba(255,255,255,0.07)', border: '1px solid rgba(255,255,255,0.08)' }}>
                                    <Loader2 size={14} className="animate-spin text-purple-400" />
                                    <span className="text-xs text-gray-400">Thinking...</span>
                                </div>
                            </div>
                        )}

                        {/* Auto-fill success banner */}
                        {generatedUrl && (
                            <div
                                className="mx-1 p-2 rounded-xl text-xs text-center font-medium"
                                style={{ background: 'rgba(16,185,129,0.2)', border: '1px solid rgba(16,185,129,0.4)', color: '#34d399' }}
                            >
                                ✅ RTSP URL auto-filled in the Source field!
                            </div>
                        )}

                        <div ref={bottomRef} />
                    </div>

                    {/* Input Area */}
                    <div
                        className="px-3 py-3 shrink-0"
                        style={{ borderTop: '1px solid rgba(255,255,255,0.08)', background: 'rgba(0,0,0,0.3)' }}
                    >
                        <div
                            className="flex items-center gap-2 px-3 py-2 rounded-xl"
                            style={{ background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.12)' }}
                        >
                            <input
                                ref={inputRef}
                                type="text"
                                value={input}
                                onChange={e => setInput(e.target.value)}
                                onKeyDown={handleKeyDown}
                                placeholder="Type your answer..."
                                disabled={loading}
                                className="flex-1 bg-transparent text-sm text-white placeholder-gray-500 outline-none"
                            />
                            <button
                                onClick={handleSend}
                                disabled={!input.trim() || loading}
                                className="p-1.5 rounded-lg transition-all duration-200 disabled:opacity-30 hover:scale-110 active:scale-95"
                                style={{ background: 'linear-gradient(135deg, #2563eb, #7c3aed)' }}
                            >
                                <Send size={14} />
                            </button>
                        </div>
                        <p className="text-center text-xs mt-1.5" style={{ color: 'rgba(107,114,128,0.7)' }}>
                            Press Enter to send
                        </p>
                    </div>
                </div>
            )}
        </>
    );
};

export default RtspChatbot;
