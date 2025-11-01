import express from "express";
import cors from "cors";
import { GoogleGenerativeAI } from "@google/generative-ai";

const app = express();
app.use(cors());
app.use(express.json());

const genAI = new GoogleGenerativeAI(process.env.GEMINI_API_KEY); // Keep key in .env file
const model = genAI.getGenerativeModel({ model: "gemini-1.5-flash" });

app.post("/api/chat", async (req, res) => {
  try {
    const { prompt } = req.body;
    const result = await model.generateContent(prompt);
    const reply = result.response.text();
    res.json({ text: reply });
  } catch (err) {
    console.error("Gemini API Error:", err);
    res.status(500).json({ error: "AI request failed" });
  }
});

app.listen(5000, () => console.log("✅ Server running on http://localhost:5000"));
