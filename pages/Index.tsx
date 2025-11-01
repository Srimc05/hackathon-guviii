"use client";

import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { supabase } from "@/integrations/supabase/client";
import { Header } from "@/components/Header";
import { CompoundUpload } from "@/components/CompoundUpload";
import { CompoundList } from "@/components/CompoundList";
import { ExperimentResults } from "@/components/ExperimentResults";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Loader2, FlaskConical } from "lucide-react";
import { toast } from "sonner";
import { Chatbot } from "@/components/ui/Chatbot";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { motion } from "framer-motion";
import { Button } from "@/components/ui/button";
import { TypewriterEffect } from "../components/ui/typewriter-effect"; // ✅ Added import

const Index = () => {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [userEmail, setUserEmail] = useState<string>("");
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [selectedCompoundId, setSelectedCompoundId] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [results, setResults] = useState<unknown>(null);

  useEffect(() => {
    checkAuth();

    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (!session) navigate("/auth");
      else setUserEmail(session.user.email || "");
    });

    return () => subscription.unsubscribe();
  }, [navigate]);

  const checkAuth = async () => {
    try {
      const { data: { session } } = await supabase.auth.getSession();
      if (!session) navigate("/auth");
      else setUserEmail(session.user.email || "");
    } catch {
      navigate("/auth");
    } finally {
      setLoading(false);
    }
  };

  const handleCompoundCreated = (compoundId: string) => {
    setRefreshTrigger(prev => prev + 1);
    setSelectedCompoundId(compoundId);
  };

  const handleAnalyze = async (compoundId: string) => {
    setSelectedCompoundId(compoundId);
    setAnalyzing(true);
    setResults(null);

    try {
      const { data: compound } = await supabase.from("compounds").select("*").eq("id", compoundId).single();
      if (!compound) throw new Error("Compound not found");

      await supabase.from("compounds").update({ status: "analyzing" }).eq("id", compoundId);

      const { data: functionData, error: functionError } = await supabase.functions.invoke("analyze-compound", {
        body: { compoundId, smiles: compound.smiles, name: compound.name },
      });

      if (functionError) throw functionError;
      setResults(functionData);

      await supabase.from("experiments").insert({
        compound_id: compoundId,
        user_id: (await supabase.auth.getUser()).data.user?.id,
        experiment_type: "admet",
        model_version: functionData.modelVersion || "v1.0",
        parameters: {},
        results: functionData,
        status: "completed",
        started_at: new Date().toISOString(),
        finished_at: new Date().toISOString(),
        runtime_seconds: functionData.runtime,
      });

      await supabase.from("compounds").update({ status: "completed" }).eq("id", compoundId);
      await supabase.from("audit_logs").insert({
        user_id: (await supabase.auth.getUser()).data.user?.id,
        action: "experiment_completed",
        details: { compound_id: compoundId, type: "admet" },
      });

      toast.success("Analysis completed successfully!");
      setRefreshTrigger(prev => prev + 1);
    } catch (error: unknown) {
      toast.error(error.message || "Analysis failed");
      await supabase.from("compounds").update({ status: "failed" }).eq("id", compoundId);
    } finally {
      setAnalyzing(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-blue-900 via-slate-900 to-black">
        <Loader2 className="h-10 w-10 animate-spin text-blue-400" />
      </div>
    );
  }

  return (
    <div className="relative min-h-screen font-[Poppins] bg-gradient-to-br from-slate-950 via-slate-900 to-blue-950 text-white">
      <Header userEmail={userEmail} />

      <main className="container mx-auto max-w-7xl py-16 px-6 space-y-10 relative z-10">
        {/* ---------- Header Section with Typewriter ---------- */}
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
          className="text-center space-y-3"
        >
          <h1 className="text-4xl font-bold text-gray-200">
  <span className="text-[#22c55e]">GUVI-MED</span> Drug Discovery
</h1>


          <div className="flex flex-col items-center justify-center mt-4">
            <TypewriterEffect
              words={[
                { text: "AI-powered", className: "text-blue-400" },
                { text: "molecular", className: "text-blue-400" },
                { text: "analysis", className: "text-blue-400" },
                { text: "—" ,className: "text-white" },
                { text: "Predict,", className: "text-blue-400" },
                { text: "analyze,", className: "text-blue-400" },
                { text: "and", className: "text-blue-400" },
                { text: "accelerate", className: "text-blue-400" },
                { text: "your", className: "text-blue-400" },
                { text: "research.", className: "text-blue-400" },
              ]}
            />
          </div>
        </motion.div>

        {/* ---------- Main Tabs Section ---------- */}
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
          className="bg-white/10 backdrop-blur-lg border border-white/10 rounded-3xl p-10 shadow-2xl"
        >
          <Tabs defaultValue="analyze" className="space-y-10">
            <TabsList className="flex justify-center gap-4 bg-white/10 backdrop-blur-md p-1 rounded-xl w-fit mx-auto">
              <TabsTrigger
                value="analyze"
                className="data-[state=active]:bg-blue-500 text-white data-[state=active]:text-white px-6 py-2 rounded-lg text-sm font-semibold transition-all"
              >
                Analyze Compound
              </TabsTrigger>
              <TabsTrigger
                value="compounds"
                className="data-[state=active]:bg-blue-500 text-white data-[state=active]:text-white px-6 py-2 rounded-lg text-sm font-semibold transition-all"
              >
                My Compounds
              </TabsTrigger>
            </TabsList>

            {/* --- Analyze Tab --- */}
            <TabsContent value="analyze" className="space-y-8">
              <div className="grid lg:grid-cols-2 gap-10">
                <Card className="bg-white/10 border-white/10 backdrop-blur-lg hover:bg-white/15 transition-all">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2 text-lg font-semibold text-blue-300">
                      
                      Upload Compound
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <CompoundUpload onCompoundCreated={handleCompoundCreated} />
                  </CardContent>
                </Card>

                {(analyzing || results) && selectedCompoundId && (
                  <Card className="bg-white/10 border-white/10 backdrop-blur-lg hover:bg-white/15 transition-all">
                    <CardHeader>
                      <CardTitle className="text-blue-300 font-semibold">Molecular Insights</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <ExperimentResults
                        compoundName="Current Compound"
                        results={results}
                        loading={analyzing}
                      />
                    </CardContent>
                  </Card>
                )}
              </div>
            </TabsContent>

            {/* --- Compounds Tab --- */}
            <TabsContent value="compounds" className="space-y-8">
              <Card className="bg-white/10 border-white/10 backdrop-blur-lg hover:bg-white/15 transition-all">
                <CardHeader>
                  <CardTitle className="text-blue-300 font-semibold">Compound Library</CardTitle>
                </CardHeader>
                <CardContent>
                  <CompoundList refreshTrigger={refreshTrigger} onAnalyze={handleAnalyze} />
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </motion.div>
      </main>

      <Chatbot />
    </div>
  );
};

export default Index;
