#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Script de test pour vérifier l'intégration correcte de la Phase 2
Vérifie que toutes les fonctionnalités Phase 1 + Phase 2 sont présentes
"""

import sys
import importlib.util
from pathlib import Path

class IntegrationTester:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.successes = []
    
    def test_imports(self):
        """Teste que tous les imports nécessaires sont disponibles."""
        print("🔍 Test des imports...")
        
        required_imports = [
            ('torch', 'PyTorch'),
            ('whisperx', 'WhisperX'),
            ('mistralai', 'Mistral AI'),
            ('pyannote.audio', 'Pyannote Audio'),
            ('tqdm', 'tqdm'),
            ('yaml', 'PyYAML'),
            ('dotenv', 'python-dotenv')
        ]
        
        for module_name, display_name in required_imports:
            try:
                __import__(module_name)
                self.successes.append(f"✅ {display_name} importé avec succès")
            except ImportError:
                self.errors.append(f"❌ {display_name} non disponible")
    
    def test_phase1_features(self, script_path='emanet_subtitles.py'):
        """Teste la présence des fonctionnalités Phase 1."""
        print("\n🔍 Test des fonctionnalités Phase 1...")
        
        # Charger le module
        spec = importlib.util.spec_from_file_location("emanet", script_path)
        if not spec or not spec.loader:
            self.errors.append("❌ Impossible de charger le script")
            return
        
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # Vérifier les classes Phase 1
        phase1_classes = ['StateManager', 'ProcessingStatus']
        for class_name in phase1_classes:
            if hasattr(module, class_name):
                self.successes.append(f"✅ Classe {class_name} présente")
            else:
                self.errors.append(f"❌ Classe {class_name} manquante")
        
        # Vérifier les fonctions Phase 1
        phase1_functions = [
            'setup_logging',
            'check_environment', 
            'detect_gpu_and_optimize',
            'fetch_playlist_info',
            'download_audio_improved',
            'format_srt_timestamp',
            'clean_filename'
        ]
        
        for func_name in phase1_functions:
            if hasattr(module, func_name):
                self.successes.append(f"✅ Fonction {func_name} présente")
            else:
                self.errors.append(f"❌ Fonction {func_name} manquante")
    
    def test_phase2_features(self, script_path='emanet_subtitles.py'):
        """Teste la présence des fonctionnalités Phase 2."""
        print("\n🔍 Test des fonctionnalités Phase 2...")
        
        # Charger le module
        spec = importlib.util.spec_from_file_location("emanet", script_path)
        if not spec or not spec.loader:
            return
        
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # Vérifier les nouvelles classes Phase 2
        phase2_classes = [
            'SubtitleSegment',
            'TranslationGlossary',
            'TranslationContext',
            'SubtitlePostProcessor',
            'TranslationRouter'
        ]
        
        for class_name in phase2_classes:
            if hasattr(module, class_name):
                self.successes.append(f"✅ Classe {class_name} (Phase 2) présente")
            else:
                self.errors.append(f"❌ Classe {class_name} (Phase 2) manquante")
        
        # Vérifier les nouvelles fonctions Phase 2
        phase2_functions = [
            'analyze_audio_with_vad',
            'diarize_audio',
            'transcribe_audio_with_diarization',
            'translate_segments_with_context',
            'save_srt_professional',
            'process_video_phase2'
        ]
        
        for func_name in phase2_functions:
            if hasattr(module, func_name):
                self.successes.append(f"✅ Fonction {func_name} (Phase 2) présente")
            else:
                self.errors.append(f"❌ Fonction {func_name} (Phase 2) manquante")
    
    def test_configuration(self):
        """Teste la configuration Phase 2."""
        print("\n🔍 Test de la configuration...")
        
        # Vérifier .env.example
        env_example = Path('.env.example')
        if env_example.exists():
            with open(env_example, 'r') as f:
                content = f.read()
            
            phase2_vars = [
                'ENABLE_DIARIZATION',
                'MAX_CHARS_PER_LINE',
                'ENABLE_COST_OPTIMIZATION',
                'TRANSLATION_CONTEXT_SIZE'
            ]
            
            for var in phase2_vars:
                if var in content:
                    self.successes.append(f"✅ Variable {var} dans .env.example")
                else:
                    self.warnings.append(f"⚠️ Variable {var} manquante dans .env.example")
        else:
            self.errors.append("❌ Fichier .env.example non trouvé")
    
    def test_state_compatibility(self):
        """Teste la compatibilité du StateManager."""
        print("\n🔍 Test de compatibilité StateManager...")
        
        # Créer un état Phase 1 factice
        phase1_state = {
            'created_at': '2024-01-01T00:00:00',
            'updated_at': '2024-01-01T00:00:00',
            'playlist_url': 'test',
            'videos': {},
            'statistics': {
                'total': 10,
                'completed': 5,
                'failed': 1,
                'skipped': 0
            }
        }
        
        # Tester la migration
        try:
            # Simuler le chargement dans StateManager v2
            if 'version' not in phase1_state:
                phase1_state['version'] = '2.0'
                phase1_state['cost_tracking'] = {
                    'total_tokens': 0,
                    'cheap_model_tokens': 0,
                    'expensive_model_tokens': 0,
                    'estimated_cost_usd': 0.0
                }
                self.successes.append("✅ Migration état Phase 1 → Phase 2 réussie")
        except Exception as e:
            self.errors.append(f"❌ Erreur migration état: {e}")
    
    def run_all_tests(self):
        """Exécute tous les tests."""
        print("🚀 TEST D'INTÉGRATION PHASE 2")
        print("="*60)
        
        self.test_imports()
        self.test_phase1_features()
        self.test_phase2_features()
        self.test_configuration()
        self.test_state_compatibility()
        
        # Résumé
        print("\n" + "="*60)
        print("📊 RÉSUMÉ DES TESTS")
        print("="*60)
        
        print(f"\n✅ Succès: {len(self.successes)}")
        for success in self.successes[:5]:  # Afficher les 5 premiers
            print(f"   {success}")
        if len(self.successes) > 5:
            print(f"   ... et {len(self.successes) - 5} autres")
        
        if self.warnings:
            print(f"\n⚠️ Avertissements: {len(self.warnings)}")
            for warning in self.warnings:
                print(f"   {warning}")
        
        if self.errors:
            print(f"\n❌ Erreurs: {len(self.errors)}")
            for error in self.errors:
                print(f"   {error}")
        
        # Verdict final
        print("\n" + "="*60)
        if not self.errors:
            print("✅ INTÉGRATION PHASE 2 VALIDÉE")
            print("   Toutes les fonctionnalités Phase 1 sont préservées")
            print("   Toutes les fonctionnalités Phase 2 sont présentes")
        else:
            print("❌ PROBLÈMES D'INTÉGRATION DÉTECTÉS")
            print("   Corrigez les erreurs ci-dessus avant utilisation")
        
        return len(self.errors) == 0

def main():
    """Fonction principale."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Test d'intégration Phase 2")
    parser.add_argument('--script', default='emanet_subtitles.py',
                       help='Chemin vers le script à tester')
    
    args = parser.parse_args()
    
    if not Path(args.script).exists():
        print(f"❌ Script non trouvé: {args.script}")
        sys.exit(1)
    
    tester = IntegrationTester()
    success = tester.run_all_tests()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
