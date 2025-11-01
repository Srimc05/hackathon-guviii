import { useState } from "react";
import { Send, MessageSquare } from "lucide-react";
import { GoogleGenerativeAI } from "@google/generative-ai";

export const Chatbot = () => {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<{ sender: string; text: string }[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const GEMINI_API_KEY = "replace your api";
  const genAI = new GoogleGenerativeAI(GEMINI_API_KEY);
  const model = genAI.getGenerativeModel({ model: "gemini-2.5-flash" });

  const handleSend = async () => {
    if (!input.trim()) return;

    const userMsg = { sender: "user", text: input };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const chat = model.startChat({
        history: messages.map((msg) => ({
          role: msg.sender === "user" ? "user" : "model",
          parts: [{ text: msg.text }],
        })),
      });

      // 🧠 Natural conversational prompt
      const prompt = `
      You are **GuviMed AI**, a helpful medicinal chemistry expert.
      Answer in a short, natural, and professional way.
      Be clear and to the point — explain the compound, its category, and its key medicinal properties.
      Avoid unnecessary formatting or JSON structures.
      
      Example:
      "Aspirin Derivative 1 is an analgesic and anti-inflammatory compound. It works mainly by inhibiting COX enzymes and reducing prostaglandin synthesis. It has good oral bioavailability and low toxicity."

      Now analyze this compound: ${input}
      `;

      const result = await chat.sendMessage(prompt);
      const aiReply = result.response?.text()?.trim();

      if (!aiReply || aiReply === "") throw new Error("Empty AI response");

      setMessages((prev) => [...prev, { sender: "ai", text: aiReply }]);
    } catch (err) {
      console.error("Gemini Error:", err);
      setMessages((prev) => [
        ...prev,
        { sender: "ai", text: "⚠️ Error: Unable to process AI response. Try again." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-6 right-6 z-50">
      {!isOpen ? (
        <button
          onClick={() => setIsOpen(true)}
          className="bg-emerald-500 hover:bg-emerald-600 text-white p-4 rounded-full shadow-lg transition-all"
        >
          <MessageSquare className="h-6 w-6" />
        </button>
      ) : (
        <div className="bg-[#0F172A] border border-white/10 rounded-2xl shadow-2xl w-80 h-[480px] flex flex-col overflow-hidden">
          {/* Header */}
          <div className="bg-emerald-600 text-white text-center py-3 font-semibold relative">
            GuviMed Assistant
            <button
              onClick={() => setIsOpen(false)}
              className="absolute right-3 top-2 text-white/80 hover:text-white"
            >
              ✕
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3 text-sm scrollbar-thin scrollbar-thumb-slate-700 scrollbar-track-transparent">
            {messages.map((msg, i) => (
              <div
                key={i}
                className={`p-2 rounded-lg w-fit max-w-[90%] ${
                  msg.sender === "user"
                    ? "ml-auto bg-emerald-500/20 text-emerald-200"
                    : "bg-slate-800/60 text-blue-200"
                }`}
              >
                {msg.text}
              </div>
            ))}
            {loading && <div className="text-gray-400 text-sm italic">Thinking...</div>}
          </div>

          {/* Input */}
          <div className="p-3 border-t border-white/10 flex gap-2 bg-slate-800/70">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSend()}
              placeholder="Ask GuviMed AI..."
              className="flex-1 bg-transparent outline-none text-white placeholder-gray-400 text-sm"
              disabled={loading}
            />
            <button
              onClick={handleSend}
              disabled={loading}
              className="bg-emerald-500 hover:bg-emerald-600 text-white px-3 py-1 rounded-lg transition-all disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
