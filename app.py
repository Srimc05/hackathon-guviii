"""
Drug Discovery AI - Hugging Face Spaces Deployment
Multi-Head Attention + LSTM Model for Molecular Property Prediction
"""

import gradio as gr
import torch
import torch.nn as nn
import numpy as np
import pickle
import json
import math
from typing import Dict, List, Tuple
import pandas as pd

# ========== Model Architecture ==========
class MultiHeadAttention(nn.Module):
    """Multi-head self-attention mechanism"""
    
    def __init__(self, embed_dim, num_heads=8, dropout=0.1):
        super(MultiHeadAttention, self).__init__()
        assert embed_dim % num_heads == 0
        
        self.embed_dim = embed_dim
        self.num_heads = num_heads
        self.head_dim = embed_dim // num_heads
        self.scale = math.sqrt(self.head_dim)
        
        self.q_linear = nn.Linear(embed_dim, embed_dim)
        self.k_linear = nn.Linear(embed_dim, embed_dim)
        self.v_linear = nn.Linear(embed_dim, embed_dim)
        self.out_linear = nn.Linear(embed_dim, embed_dim)
        
        self.dropout = nn.Dropout(dropout)
        self.layer_norm = nn.LayerNorm(embed_dim)
        
    def forward(self, x, mask=None):
        batch_size, seq_len, _ = x.size()
        residual = x
        
        Q = self.q_linear(x).view(batch_size, seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        K = self.k_linear(x).view(batch_size, seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        V = self.v_linear(x).view(batch_size, seq_len, self.num_heads, self.head_dim).transpose(1, 2)
        
        scores = torch.matmul(Q, K.transpose(-2, -1)) / self.scale
        
        if mask is not None:
            mask = mask.unsqueeze(1).unsqueeze(2)
            scores = scores.masked_fill(mask == 0, -1e9)
        
        attn_weights = torch.softmax(scores, dim=-1)
        attn_weights = self.dropout(attn_weights)
        
        attn_output = torch.matmul(attn_weights, V)
        attn_output = attn_output.transpose(1, 2).contiguous().view(batch_size, seq_len, self.embed_dim)
        output = self.out_linear(attn_output)
        
        output = self.layer_norm(residual + self.dropout(output))
        return output, attn_weights


class DrugPropertyPredictorWithAttention(nn.Module):
    """Advanced model with Multi-Head Attention + LSTM"""
    
    def __init__(self, vocab_size=36, embedding_dim=128, hidden_dim=256,
                 num_heads=8, num_attention_layers=2,
                 mol_feature_dim=17, num_contexts=15, num_outputs=6):
        super(DrugPropertyPredictorWithAttention, self).__init__()
        
        self.embedding = nn.Embedding(vocab_size, embedding_dim, padding_idx=0)
        self.embedding_dropout = nn.Dropout(0.1)
        
        self.attention_layers = nn.ModuleList([
            MultiHeadAttention(embedding_dim, num_heads=num_heads, dropout=0.1)
            for _ in range(num_attention_layers)
        ])
        
        self.lstm = nn.LSTM(
            embedding_dim, hidden_dim, batch_first=True,
            num_layers=2, dropout=0.3, bidirectional=True
        )
        
        self.context_embedding = nn.Embedding(num_contexts, 64)
        
        self.mol_fc = nn.Sequential(
            nn.Linear(mol_feature_dim, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.2),
            nn.Linear(128, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.2),
            nn.Linear(128, 64),
            nn.ReLU()
        )
        
        self.attention_pooling = nn.Sequential(
            nn.Linear(hidden_dim * 2, 128),
            nn.Tanh(),
            nn.Linear(128, 1)
        )
        
        combined_dim = hidden_dim * 2 + 64 + 64
        self.fc = nn.Sequential(
            nn.Linear(combined_dim, 512),
            nn.ReLU(),
            nn.BatchNorm1d(512),
            nn.Dropout(0.3),
            nn.Linear(512, 384),
            nn.ReLU(),
            nn.BatchNorm1d(384),
            nn.Dropout(0.25),
            nn.Linear(384, 256),
            nn.ReLU(),
            nn.BatchNorm1d(256),
            nn.Dropout(0.2),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Linear(128, num_outputs)
        )
        
    def forward(self, smiles_encoded, padding_mask, mol_features, context):
        embedded = self.embedding(smiles_encoded)
        embedded = self.embedding_dropout(embedded)
        
        attn_output = embedded
        for attention_layer in self.attention_layers:
            attn_output, _ = attention_layer(attn_output, mask=padding_mask)
        
        lstm_out, (hidden, _) = self.lstm(attn_output)
        
        attn_weights = self.attention_pooling(lstm_out)
        attn_weights = torch.softmax(attn_weights, dim=1)
        lstm_features = torch.sum(lstm_out * attn_weights, dim=1)
        
        mol_out = self.mol_fc(mol_features)
        context_out = self.context_embedding(context)
        
        combined = torch.cat([lstm_features, mol_out, context_out], dim=1)
        output = self.fc(combined)
        return output


class SMILESFeaturizer:
    """SMILES tokenizer and feature extractor"""
    
    def __init__(self, max_length=150):
        self.max_length = max_length
        self.vocab = {
            'pad': 0, 'C': 1, 'N': 2, 'O': 3, 'S': 4, 'F': 5, 'Cl': 6, 'Br': 7,
            'c': 8, 'n': 9, 'o': 10, 's': 11, '(': 12, ')': 13, '=': 14, '#': 15,
            '[': 16, ']': 17, '1': 18, '2': 19, '3': 20, '4': 21, '5': 22, '6': 23,
            '+': 24, '-': 25, '@': 26, 'H': 27, '/': 28, '\\': 29, '7': 30, '8': 31,
            '9': 32, 'I': 33, 'P': 34, '.': 35
        }
    
    def tokenize(self, smiles):
        tokens = []
        i = 0
        while i < len(smiles):
            if i < len(smiles) - 1 and smiles[i:i+2] in ['Cl', 'Br']:
                tokens.append(smiles[i:i+2])
                i += 2
            else:
                tokens.append(smiles[i])
                i += 1
        return tokens
    
    def encode(self, smiles):
        tokens = self.tokenize(smiles)
        encoded = [self.vocab.get(t, 0) for t in tokens[:self.max_length]]
        encoded += [0] * (self.max_length - len(encoded))
        return encoded
    
    def extract_features(self, smiles):
        features = []
        features.append(len(smiles))
        features.append(smiles.count('C') + smiles.count('c'))
        features.append(smiles.count('N') + smiles.count('n'))
        features.append(smiles.count('O') + smiles.count('o'))
        features.append(smiles.count('S') + smiles.count('s'))
        features.append(smiles.count('F'))
        features.append(smiles.count('Cl'))
        features.append(smiles.count('Br'))
        features.append(smiles.count('I'))
        features.append(smiles.count('='))
        features.append(smiles.count('#'))
        features.append(smiles.count('('))
        aromatic = smiles.count('c') + smiles.count('n') + smiles.count('o') + smiles.count('s')
        features.append(aromatic)
        ring_count = sum([smiles.count(str(i)) for i in range(1, 10)])
        features.append(ring_count)
        hetero = (smiles.count('N') + smiles.count('n') +
                 smiles.count('O') + smiles.count('o') +
                 smiles.count('S') + smiles.count('s'))
        features.append(hetero)
        features.append(smiles.count('['))
        features.append(smiles.count('@'))
        return np.array(features, dtype=np.float32)


# ========== Inference Engine ==========
class DrugPropertyPredictor:
    """Inference engine for drug property prediction"""
    
    def __init__(self):
        self.device = torch.device('cpu')
        
        # Load featurizer and label encoder from your files
        try:
            with open('featurizer.pkl', 'rb') as f:
                self.featurizer = pickle.load(f)
            print("✓ Featurizer loaded from featurizer.pkl")
        except:
            self.featurizer = SMILESFeaturizer(max_length=150)
            print("⚠ Using default featurizer")
        
        try:
            with open('label_encoder.pkl', 'rb') as f:
                self.label_encoder = pickle.load(f)
            self.context_labels = list(self.label_encoder.classes_)
            print(f"✓ Label encoder loaded with {len(self.context_labels)} contexts")
        except:
            self.context_labels = ['General', 'Anticancer', 'Antibiotic', 'Antiviral', 
                                  'CNS', 'Cardiovascular', 'Metabolic', 'Immunology',
                                  'Inflammation', 'Pain', 'Psychiatric', 'Dermatology',
                                  'Gastrointestinal', 'Respiratory', 'Other']
            print("⚠ Using default context labels")
        
        # Load model config
        try:
            with open('model_config.json', 'r') as f:
                config = json.load(f)
            print("✓ Model config loaded")
        except:
            config = {
                'vocab_size': 36,
                'embedding_dim': 128,
                'hidden_dim': 256,
                'num_heads': 8,
                'num_attention_layers': 2,
                'mol_feature_dim': 17,
                'num_contexts': len(self.context_labels),
                'num_outputs': 6
            }
            print("⚠ Using default model config")
        
        # Initialize model
        self.model = DrugPropertyPredictorWithAttention(**config)
        
        # Load trained weights - try both file names
        model_loaded = False
        for model_path in ['best_model_attention.pth', 'drug_model_attention_final.pth']:
            try:
                self.model.load_state_dict(torch.load(model_path, map_location=self.device))
                self.model.eval()
                print(f"✓ Model loaded from {model_path}")
                model_loaded = True
                break
            except Exception as e:
                continue
        
        if not model_loaded:
            print("⚠ Model weights not found - using random initialization for demo")
        
        self.property_names = ['LogP', 'LogS', 'TPSA', 'hERG', 'CYP3A4', 'BBB']
        
    def predict(self, smiles: str, context: str = "General") -> Tuple[str, str, str]:
        """Predict molecular properties and return formatted results"""
        
        # Validate SMILES
        if not smiles or len(smiles) < 3:
            return "❌ Error: Invalid SMILES notation", "", ""
        
        # Encode inputs
        try:
            smiles_encoded = torch.tensor(
                [self.featurizer.encode(smiles)],
                dtype=torch.long
            ).to(self.device)
            
            padding_mask = (smiles_encoded != 0).float().to(self.device)
            
            mol_features = torch.tensor(
                [self.featurizer.extract_features(smiles)],
                dtype=torch.float32
            ).to(self.device)
            
            # Handle context encoding
            if hasattr(self, 'label_encoder'):
                try:
                    context_idx = self.label_encoder.transform([context])[0]
                except:
                    context_idx = 0  # Default to first context if not found
            else:
                context_idx = self.context_labels.index(context) if context in self.context_labels else 0
            
            context_encoded = torch.tensor([context_idx], dtype=torch.long).to(self.device)
            
        except Exception as e:
            return f"❌ Error processing SMILES: {str(e)}", "", ""
        
        # Predict
        with torch.no_grad():
            predictions = self.model(smiles_encoded, padding_mask, mol_features, context_encoded)
            predictions = predictions.cpu().numpy()[0]
        
        # Format results
        properties_html = self._format_properties(predictions)
        drug_likeness_html = self._format_drug_likeness(predictions, smiles)
        summary_html = self._format_summary(smiles, context, predictions)
        
        return summary_html, properties_html, drug_likeness_html
    
    def _format_properties(self, predictions: np.ndarray) -> str:
        """Format properties as HTML table"""
        
        property_info = {
            'LogP': {'unit': '', 'desc': 'Lipophilicity'},
            'LogS': {'unit': 'log mol/L', 'desc': 'Aqueous Solubility'},
            'TPSA': {'unit': 'Ų', 'desc': 'Polar Surface Area'},
            'hERG': {'unit': '', 'desc': 'Cardiotoxicity Risk'},
            'CYP3A4': {'unit': '', 'desc': 'Drug Interaction Risk'},
            'BBB': {'unit': '', 'desc': 'Brain Penetration'}
        }
        
        html = """
        <div style='font-family: Arial, sans-serif;'>
        <table style='width: 100%; border-collapse: collapse; margin-top: 10px;'>
        <thead>
            <tr style='background: #f0f0f0; border-bottom: 2px solid #333;'>
                <th style='padding: 12px; text-align: left;'>Property</th>
                <th style='padding: 12px; text-align: center;'>Value</th>
                <th style='padding: 12px; text-align: left;'>Interpretation</th>
            </tr>
        </thead>
        <tbody>
        """
        
        for i, prop_name in enumerate(self.property_names):
            value = float(predictions[i])
            info = property_info[prop_name]
            interpretation = self._interpret_property(prop_name, value)
            
            # Color coding
            if prop_name in ['hERG', 'CYP3A4']:
                color = '#d4edda' if value < 0.5 else '#f8d7da' if value > 0.7 else '#fff3cd'
            elif prop_name == 'BBB':
                color = '#d4edda' if value > 0.6 else '#fff3cd'
            else:
                color = '#ffffff'
            
            value_str = f"{value:.2f} {info['unit']}" if info['unit'] else f"{value:.2f}"
            
            html += f"""
            <tr style='border-bottom: 1px solid #ddd; background: {color};'>
                <td style='padding: 12px;'><strong>{info['desc']}</strong><br><small>{prop_name}</small></td>
                <td style='padding: 12px; text-align: center; font-size: 18px;'><strong>{value_str}</strong></td>
                <td style='padding: 12px; font-size: 14px;'>{interpretation}</td>
            </tr>
            """
        
        html += """
        </tbody>
        </table>
        </div>
        """
        
        return html
    
    def _format_drug_likeness(self, predictions: np.ndarray, smiles: str) -> str:
        """Format drug-likeness assessment"""
        
        logp = float(predictions[0])
        tpsa = float(predictions[2])
        herg = float(predictions[3])
        cyp3a4 = float(predictions[4])
        
        # Lipinski's Rule of Five
        lipinski_pass = (-0.5 <= logp <= 5) and (tpsa <= 140)
        
        # Safety score
        safety_score = ((1 - herg) * 0.6 + (1 - cyp3a4) * 0.4) * 100
        
        # Bioavailability score
        bioavail_score = 100
        if logp < 0 or logp > 5:
            bioavail_score -= 30
        if tpsa > 140:
            bioavail_score -= 30
        if predictions[1] < -6:  # LogS
            bioavail_score -= 20
        bioavail_score = max(0, bioavail_score)
        
        overall_score = (safety_score + bioavail_score) / 2
        
        # Recommendation
        if safety_score >= 70 and bioavail_score >= 70 and lipinski_pass:
            recommendation = "✅ Excellent drug candidate - proceed with development"
            rec_color = "#d4edda"
        elif safety_score >= 50 and bioavail_score >= 50:
            recommendation = "⚠️ Promising candidate - optimize properties"
            rec_color = "#fff3cd"
        else:
            recommendation = "❌ Significant issues - major modifications needed"
            rec_color = "#f8d7da"
        
        html = f"""
        <div style='font-family: Arial, sans-serif;'>
        <div style='background: {rec_color}; padding: 15px; border-radius: 8px; margin-bottom: 15px;'>
            <h3 style='margin-top: 0;'>{recommendation}</h3>
        </div>
        
        <div style='display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin-bottom: 15px;'>
            <div style='background: #f8f9fa; padding: 15px; border-radius: 8px; text-align: center;'>
                <div style='font-size: 36px; font-weight: bold; color: {'#28a745' if safety_score >= 70 else '#ffc107' if safety_score >= 50 else '#dc3545'};'>{safety_score:.1f}</div>
                <div style='margin-top: 5px;'>Safety Score</div>
            </div>
            <div style='background: #f8f9fa; padding: 15px; border-radius: 8px; text-align: center;'>
                <div style='font-size: 36px; font-weight: bold; color: {'#28a745' if bioavail_score >= 70 else '#ffc107' if bioavail_score >= 50 else '#dc3545'};'>{bioavail_score:.1f}</div>
                <div style='margin-top: 5px;'>Bioavailability Score</div>
            </div>
        </div>
        
        <div style='background: #f8f9fa; padding: 15px; border-radius: 8px; text-align: center;'>
            <div style='font-size: 48px; font-weight: bold; color: {'#28a745' if overall_score >= 70 else '#ffc107' if overall_score >= 50 else '#dc3545'};'>{overall_score:.1f}/100</div>
            <div style='margin-top: 5px; font-size: 18px;'>Overall Drug-Likeness</div>
        </div>
        
        <div style='margin-top: 15px; padding: 10px; background: #e9ecef; border-radius: 5px;'>
            <strong>Lipinski's Rule of Five:</strong> {'✓ PASS' if lipinski_pass else '✗ FAIL'}
        </div>
        </div>
        """
        
        return html
    
    def _format_summary(self, smiles: str, context: str, predictions: np.ndarray) -> str:
        """Format summary information"""
        
        html = f"""
        <div style='font-family: Arial, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; border-radius: 10px;'>
            <h2 style='margin-top: 0;'>🧬 Molecular Analysis Complete</h2>
            <div style='background: rgba(255,255,255,0.1); padding: 10px; border-radius: 5px; margin-top: 10px;'>
                <strong>SMILES:</strong> <code style='background: rgba(0,0,0,0.2); padding: 3px 8px; border-radius: 3px;'>{smiles}</code><br>
                <strong>Context:</strong> {context}<br>
                <strong>Model:</strong> Multi-Head Attention + BiLSTM
            </div>
        </div>
        """
        
        return html
    
    def _interpret_property(self, property_name: str, value: float) -> str:
        """Provide interpretation for property values"""
        
        interpretations = {
            'LogP': [
                (-100, 0, "Very low lipophilicity"),
                (0, 1, "Low lipophilicity"),
                (1, 3, "Optimal for oral drugs"),
                (3, 5, "High lipophilicity"),
                (5, 100, "Very high - potential toxicity")
            ],
            'LogS': [
                (-100, -6, "Poorly soluble"),
                (-6, -4, "Low solubility"),
                (-4, -2, "Moderate solubility"),
                (-2, 0, "Good solubility"),
                (0, 100, "Excellent solubility")
            ],
            'TPSA': [
                (0, 40, "Excellent BBB penetration"),
                (40, 70, "Good oral bioavailability"),
                (70, 100, "Moderate bioavailability"),
                (100, 140, "Limited bioavailability"),
                (140, 1000, "Poor oral bioavailability")
            ],
            'hERG': [
                (0, 0.3, "Low cardiotoxicity risk"),
                (0.3, 0.5, "Moderate risk"),
                (0.5, 0.7, "High risk"),
                (0.7, 1.0, "Very high risk")
            ],
            'CYP3A4': [
                (0, 0.3, "Low DDI potential"),
                (0.3, 0.5, "Moderate DDI potential"),
                (0.5, 0.7, "High DDI potential"),
                (0.7, 1.0, "Very high DDI potential")
            ],
            'BBB': [
                (0, 0.3, "Poor BBB penetration"),
                (0.3, 0.6, "Moderate penetration"),
                (0.6, 0.8, "Good penetration"),
                (0.8, 1.0, "Excellent penetration")
            ]
        }
        
        for min_val, max_val, interp in interpretations[property_name]:
            if min_val <= value < max_val:
                return interp
        
        return "Outside typical range"


# ========== Initialize Predictor ==========
print("=" * 70)
print("Initializing Drug Discovery AI Model...")
print("=" * 70)
predictor = DrugPropertyPredictor()
print("=" * 70)
print("✓ Model ready for predictions!")
print("=" * 70)


# ========== Gradio Interface ==========
def predict_drug_properties(smiles: str, context: str) -> Tuple[str, str, str]:
    """Wrapper function for Gradio"""
    return predictor.predict(smiles, context)


# Example molecules
examples = [
    ["CCOc1ccc2cc(C)c(C(=O)O)cc2c1", "General"],
    ["CC(=O)Oc1ccccc1C(=O)O", "General"],  # Aspirin
    ["CC(C)Cc1ccc(C(C)C(=O)O)cc1", "Pain"],  # Ibuprofen
    ["CN1C=NC2=C1C(=O)N(C(=O)N2C)C", "CNS"],  # Caffeine
]

# Create Gradio interface
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("""
    # 🧬 Drug Discovery AI - Molecular Property Predictor
    
    **Advanced Deep Learning Model with Multi-Head Attention + BiLSTM**
    
    Predict key molecular properties from SMILES notation:
    - 💧 Lipophilicity (LogP) & Solubility (LogS)
    - 🎯 Polar Surface Area (TPSA)
    - ⚠️ Safety: hERG & CYP3A4 Risk
    - 🧠 Blood-Brain Barrier (BBB) Permeation
    """)
    
    with gr.Row():
        with gr.Column(scale=2):
            smiles_input = gr.Textbox(
                label="SMILES Notation",
                placeholder="Enter SMILES string (e.g., CCOc1ccc2cc(C)c(C(=O)O)cc2c1)",
                lines=2
            )
            context_input = gr.Dropdown(
                choices=predictor.context_labels,
                value="General",
                label="Drug Context"
            )
            predict_btn = gr.Button("🔬 Analyze Molecule", variant="primary", size="lg")
    
    summary_output = gr.HTML(label="Summary")
    
    with gr.Row():
        with gr.Column():
            properties_output = gr.HTML(label="Molecular Properties")
        with gr.Column():
            drug_likeness_output = gr.HTML(label="Drug-Likeness Assessment")
    
    gr.Markdown("### 📚 Example Molecules")
    gr.Examples(
        examples=examples,
        inputs=[smiles_input, context_input],
        outputs=[summary_output, properties_output, drug_likeness_output],
        fn=predict_drug_properties,
        cache_examples=False
    )
    
    predict_btn.click(
        fn=predict_drug_properties,
        inputs=[smiles_input, context_input],
        outputs=[summary_output, properties_output, drug_likeness_output]
    )
    
    gr.Markdown("""
    ---
    ### 📖 About
    This model uses a sophisticated architecture combining:
    - **Multi-Head Self-Attention** (8 heads, 2 layers) for capturing molecular patterns
    - **Bidirectional LSTM** for sequential processing of SMILES
    - **Molecular Descriptors** extracted from SMILES structure
    
    **Predictions include:**
    - LogP (Lipophilicity)
    - LogS (Aqueous Solubility)
    - TPSA (Topological Polar Surface Area)
    - hERG Risk (Cardiotoxicity)
    - CYP3A4 Inhibition (Drug-Drug Interactions)
    - BBB Permeation (Blood-Brain Barrier)
    
    ⚠️ **Disclaimer:** This tool is for research purposes only. Predictions should be validated experimentally.
    """)

# Launch
if __name__ == "__main__":
    demo.launch()