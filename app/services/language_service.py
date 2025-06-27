"""
Language detection and processing service for SMS-Based AI Chat Service.
Handles multiple African languages and dialects with cultural context.
"""

import re
import asyncio
from typing import Dict, Any, Optional, List, Tuple
from pathlib import Path
import json

import fasttext
from langdetect import detect
from langdetect.lang_detect_exception import LangDetectException

from ..core.config import settings
from ..core.logging import log_error, logger
from ..models.base import Language


class LanguageDetector:
    """Advanced language detection for African languages and dialects."""
    
    def __init__(self):
        self.fasttext_model = None
        self.language_patterns = self._load_language_patterns()
        self.confidence_threshold = 0.7
        
        # Language code mappings
        self.language_codes = {
            "sw": "Swahili",
            "en": "English", 
            "yo": "Yoruba",
            "ha": "Hausa",
            "lg": "Luganda",
            "ki": "Kikuyu",
            "zu": "Zulu",
            "am": "Amharic",
            "ti": "Tigrinya",
            "om": "Oromo"
        }
    
    async def initialize(self):
        """Initialize language detection models."""
        try:
            # Load fastText model for African languages
            model_path = Path(settings.language.fasttext_model_path)
            if model_path.exists():
                # Run in thread pool since fasttext is synchronous
                loop = asyncio.get_event_loop()
                self.fasttext_model = await loop.run_in_executor(
                    None, fasttext.load_model, str(model_path)
                )
                logger.info("FastText language model loaded")
            else:
                logger.warning(f"FastText model not found at {model_path}")
                
        except Exception as e:
            logger.error(f"Failed to initialize language detection: {e}")
            # Continue without fasttext - use fallback methods
    
    def _load_language_patterns(self) -> Dict[str, Dict[str, Any]]:
        """Load language-specific patterns and keywords."""
        return {
            "sw": {
                "common_words": [
                    "na", "ya", "wa", "ni", "za", "la", "kwa", "hii", "hilo", "bei",
                    "gharama", "hali", "ya", "hewa", "maji", "chakula", "shamba",
                    "mazao", "mahindi", "mchele", "jambo", "habari", "asante"
                ],
                "greetings": ["jambo", "habari", "mambo", "vipi", "poa"],
                "questions": ["je", "nini", "wapi", "lini", "vipi", "namna gani"],
                "particles": ["ya", "wa", "za", "la", "kwa", "pa", "ku", "mu"]
            },
            "yo": {
                "common_words": [
                    "ni", "ati", "fun", "si", "tabi", "owo", "ile", "oko", "omi",
                    "onje", "ewebe", "ewa", "epo", "agbon", "iru", "bawo", "kini"
                ],
                "greetings": ["bawo", "eku", "pele", "se daadaa"],
                "questions": ["kini", "nibo", "nigbawo", "bawo", "kilo"],
                "particles": ["ni", "si", "ko", "bi", "ti"]
            },
            "ha": {
                "common_words": [
                    "da", "ga", "na", "ta", "ba", "za", "kudi", "gida", "ruwa",
                    "abinci", "gona", "hatsi", "masara", "shinkafa", "sannu"
                ],
                "greetings": ["sannu", "barka", "ina kwana", "yaya"],
                "questions": ["me", "ina", "yaushe", "yaya", "wane"],
                "particles": ["da", "ga", "na", "ta", "ba", "za"]
            },
            "lg": {
                "common_words": [
                    "ne", "ku", "mu", "wa", "ba", "ki", "ssente", "nju", "mazzi",
                    "emmere", "nnimiro", "ebirime", "kasooli", "muceere", "mwasuze"
                ],
                "greetings": ["mwasuze", "osibye", "gyebale"],
                "questions": ["ki", "ludda", "ddi", "ngeri", "ani"],
                "particles": ["ne", "ku", "mu", "wa", "ba", "ki"]
            }
        }
    
    async def detect_language(self, text: str) -> Tuple[str, float]:
        """Detect language with confidence score."""
        if not text or len(text.strip()) < 3:
            return "en", 0.5
        
        text_clean = self._clean_text(text)
        
        # Try multiple detection methods
        detections = []
        
        # 1. FastText detection (if available)
        if self.fasttext_model:
            try:
                fasttext_result = await self._detect_with_fasttext(text_clean)
                if fasttext_result:
                    detections.append(fasttext_result)
            except Exception as e:
                log_error(e, {"method": "fasttext", "text": text[:50]})
        
        # 2. Pattern-based detection for African languages
        pattern_result = self._detect_with_patterns(text_clean)
        if pattern_result:
            detections.append(pattern_result)
        
        # 3. langdetect library as fallback
        try:
            langdetect_result = await self._detect_with_langdetect(text_clean)
            if langdetect_result:
                detections.append(langdetect_result)
        except Exception as e:
            log_error(e, {"method": "langdetect", "text": text[:50]})
        
        # Combine results with weighted voting
        final_detection = self._combine_detections(detections)
        
        return final_detection
    
    async def _detect_with_fasttext(self, text: str) -> Optional[Tuple[str, float]]:
        """Detect language using fastText model."""
        if not self.fasttext_model:
            return None
        
        try:
            loop = asyncio.get_event_loop()
            predictions = await loop.run_in_executor(
                None, self.fasttext_model.predict, text, 1, 0.1
            )
            
            if predictions[0]:
                # FastText returns labels like '__label__en'
                lang_code = predictions[0][0].replace("__label__", "")
                confidence = float(predictions[1][0])
                
                # Map to our supported languages
                if lang_code in self.language_codes:
                    return (lang_code, confidence)
                elif lang_code in ["sw", "swa"]:
                    return ("sw", confidence)
                elif lang_code in ["ha", "hau"]:
                    return ("ha", confidence)
                elif lang_code in ["yo", "yor"]:
                    return ("yo", confidence)
                elif lang_code in ["lg", "lug"]:
                    return ("lg", confidence)
                elif lang_code in ["en", "eng"]:
                    return ("en", confidence)
            
            return None
        except Exception as e:
            log_error(e, {"method": "fasttext", "text": text[:50]})
            return None
    
    def _detect_with_patterns(self, text: str) -> Optional[Tuple[str, float]]:
        """Detect language using pattern matching."""
        text_words = text.lower().split()
        
        if len(text_words) < 2:
            return None
        
        language_scores = {}
        
        for lang_code, patterns in self.language_patterns.items():
            score = 0.0
            total_words = len(text_words)
            
            # Check common words
            common_matches = sum(1 for word in text_words if word in patterns["common_words"])
            score += (common_matches / total_words) * 0.6
            
            # Check particles (important for agglutinative languages)
            particle_matches = sum(1 for word in text_words if word in patterns["particles"])
            score += (particle_matches / total_words) * 0.3
            
            # Check greetings (strong indicators)
            greeting_matches = sum(1 for word in text_words if word in patterns["greetings"])
            if greeting_matches > 0:
                score += 0.4
            
            # Check question words
            question_matches = sum(1 for word in text_words if word in patterns["questions"])
            score += (question_matches / total_words) * 0.2
            
            language_scores[lang_code] = score
        
        # Find the best match
        if language_scores:
            best_lang = max(language_scores, key=language_scores.get)
            best_score = language_scores[best_lang]
            
            if best_score > 0.2:  # Minimum threshold
                return (best_lang, min(best_score, 1.0))
        
        return None
    
    async def _detect_with_langdetect(self, text: str) -> Optional[Tuple[str, float]]:
        """Detect language using langdetect library."""
        try:
            loop = asyncio.get_event_loop()
            detected_lang = await loop.run_in_executor(None, detect, text)
            
            # Map common language codes to our system
            lang_mapping = {
                "sw": "sw",
                "en": "en",
                "yo": "yo", 
                "ha": "ha",
                "lg": "lg"
            }
            
            if detected_lang in lang_mapping:
                return (lang_mapping[detected_lang], 0.6)  # Medium confidence
            elif detected_lang == "en":
                return ("en", 0.7)
            
            return None
        except (LangDetectException, Exception):
            return None
    
    def _combine_detections(self, detections: List[Tuple[str, float]]) -> Tuple[str, float]:
        """Combine multiple detection results."""
        if not detections:
            return ("en", 0.5)  # Default to English
        
        if len(detections) == 1:
            return detections[0]
        
        # Weighted voting
        lang_scores = {}
        total_weight = 0
        
        for lang, confidence in detections:
            weight = confidence
            lang_scores[lang] = lang_scores.get(lang, 0) + weight
            total_weight += weight
        
        # Normalize scores
        if total_weight > 0:
            for lang in lang_scores:
                lang_scores[lang] /= total_weight
        
        # Find best language
        best_lang = max(lang_scores, key=lang_scores.get)
        best_score = lang_scores[best_lang]
        
        return (best_lang, best_score)
    
    def _clean_text(self, text: str) -> str:
        """Clean text for language detection."""
        # Remove URLs, phone numbers, and special characters
        text = re.sub(r'http[s]?://\S+', '', text)
        text = re.sub(r'\+?\d{10,15}', '', text)
        text = re.sub(r'[^\w\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def is_supported_language(self, lang_code: str) -> bool:
        """Check if language is supported."""
        return lang_code in settings.language.supported_languages


class TextProcessor:
    """Process and normalize text for different African languages."""
    
    def __init__(self):
        self.normalizations = self._load_normalizations()
    
    def _load_normalizations(self) -> Dict[str, Dict[str, str]]:
        """Load text normalizations for different languages."""
        return {
            "sw": {
                # Common Swahili text message variations
                "u": "wewe",
                "umefika": "umewasili", 
                "poa": "nzuri",
                "fiti": "nzuri",
                "si": "sio",
                "kwrr": "kwaheri"
            },
            "en": {
                # Common English SMS abbreviations
                "u": "you",
                "ur": "your", 
                "r": "are",
                "4": "for",
                "2": "to",
                "n": "and",
                "w/": "with",
                "b4": "before",
                "thru": "through"
            }
        }
    
    def normalize_text(self, text: str, language: str) -> str:
        """Normalize text based on language-specific patterns."""
        if language not in self.normalizations:
            return text
        
        words = text.split()
        normalized_words = []
        
        normalizations = self.normalizations[language]
        
        for word in words:
            word_lower = word.lower()
            if word_lower in normalizations:
                # Preserve original casing pattern
                normalized = normalizations[word_lower]
                if word.isupper():
                    normalized = normalized.upper()
                elif word.istitle():
                    normalized = normalized.title()
                normalized_words.append(normalized)
            else:
                normalized_words.append(word)
        
        return " ".join(normalized_words)
    
    def extract_location_mentions(self, text: str, language: str = "en") -> List[str]:
        """Extract location mentions from text."""
        # Common African locations and their variations
        locations = {
            "nairobi": ["nairobi", "nrb", "nbi"],
            "mombasa": ["mombasa", "msambweni"],
            "kisumu": ["kisumu", "kisumu city"],
            "nakuru": ["nakuru"],
            "eldoret": ["eldoret"],
            "lagos": ["lagos", "eko"],
            "abuja": ["abuja", "fct"],
            "kano": ["kano"],
            "kaduna": ["kaduna"],
            "kampala": ["kampala", "kla"],
            "entebbe": ["entebbe"],
            "jinja": ["jinja"],
            "dar es salaam": ["dar es salaam", "dar", "dsm"],
            "dodoma": ["dodoma"],
            "arusha": ["arusha"],
            "mwanza": ["mwanza"]
        }
        
        text_lower = text.lower()
        found_locations = []
        
        for location, variants in locations.items():
            for variant in variants:
                if variant in text_lower:
                    found_locations.append(location)
                    break
        
        return found_locations
    
    def extract_agricultural_terms(self, text: str, language: str = "en") -> List[str]:
        """Extract agricultural terms and crops mentioned."""
        ag_terms = {
            "en": {
                "crops": ["maize", "corn", "rice", "wheat", "beans", "cassava", "yam", 
                         "potato", "banana", "coffee", "tea", "cotton", "sugarcane"],
                "diseases": ["rust", "blight", "wilt", "rot", "virus", "fungus", "pest"],
                "activities": ["plant", "harvest", "fertilize", "irrigate", "spray", "weed"]
            },
            "sw": {
                "crops": ["mahindi", "mchele", "ngano", "maharage", "muhogo", "kiazi", 
                         "ndizi", "kahawa", "chai", "pambe"],
                "diseases": ["ugonjwa", "wadudu", "kuvu", "kinga"],
                "activities": ["panda", "vuna", "mbolea", "umwagilia", "nyunyiza"]
            }
        }
        
        if language not in ag_terms:
            language = "en"
        
        terms = ag_terms[language]
        text_lower = text.lower()
        found_terms = []
        
        for category, words in terms.items():
            for word in words:
                if word in text_lower:
                    found_terms.append(word)
        
        return found_terms


class LanguageService:
    """Main language service coordinating detection and processing."""
    
    def __init__(self):
        self.detector = LanguageDetector()
        self.processor = TextProcessor()
        self.initialized = False
    
    async def initialize(self):
        """Initialize language service."""
        if self.initialized:
            return
        
        try:
            await self.detector.initialize()
            self.initialized = True
            logger.info("Language service initialized")
        except Exception as e:
            logger.error(f"Failed to initialize language service: {e}")
            raise
    
    async def process_sms_text(self, text: str) -> Dict[str, Any]:
        """Process incoming SMS text with full analysis."""
        if not self.initialized:
            await self.initialize()
        
        try:
            # Detect language
            detected_lang, confidence = await self.detector.detect_language(text)
            
            # Normalize text
            normalized_text = self.processor.normalize_text(text, detected_lang)
            
            # Extract context information
            locations = self.processor.extract_location_mentions(normalized_text, detected_lang)
            ag_terms = self.processor.extract_agricultural_terms(normalized_text, detected_lang)
            
            # Determine query type based on content
            query_type = self._classify_query_type(normalized_text, detected_lang)
            
            return {
                "original_text": text,
                "normalized_text": normalized_text,
                "detected_language": detected_lang,
                "language_confidence": confidence,
                "language_name": self.detector.language_codes.get(detected_lang, "Unknown"),
                "locations_mentioned": locations,
                "agricultural_terms": ag_terms,
                "query_type": query_type,
                "is_supported": self.detector.is_supported_language(detected_lang)
            }
        except Exception as e:
            log_error(e, {"operation": "process_sms_text", "text": text[:50]})
            
            # Return fallback result
            return {
                "original_text": text,
                "normalized_text": text,
                "detected_language": "en",
                "language_confidence": 0.5,
                "language_name": "English",
                "locations_mentioned": [],
                "agricultural_terms": [],
                "query_type": "general",
                "is_supported": True
            }
    
    def _classify_query_type(self, text: str, language: str) -> str:
        """Classify the type of query based on content."""
        text_lower = text.lower()
        
        # Agricultural queries
        ag_indicators = ["farm", "crop", "plant", "harvest", "disease", "pest", "fertilizer",
                        "shamba", "mazao", "kilimo", "mbolea", "wadudu"]
        if any(indicator in text_lower for indicator in ag_indicators):
            return "agriculture"
        
        # Health queries
        health_indicators = ["sick", "pain", "medicine", "doctor", "clinic", "symptom",
                           "mgonjwa", "daktari", "dawa", "hospitali"]
        if any(indicator in text_lower for indicator in health_indicators):
            return "health"
        
        # Price/market queries
        price_indicators = ["price", "cost", "sell", "buy", "market", "bei", "gharama",
                          "uza", "nunua", "soko"]
        if any(indicator in text_lower for indicator in price_indicators):
            return "market"
        
        # Weather queries
        weather_indicators = ["weather", "rain", "sun", "temperature", "hali ya hewa",
                            "mvua", "jua", "joto"]
        if any(indicator in text_lower for indicator in weather_indicators):
            return "weather"
        
        # Education queries
        education_indicators = ["school", "exam", "study", "homework", "learn", "shule",
                              "mitihani", "soma", "elimu"]
        if any(indicator in text_lower for indicator in education_indicators):
            return "education"
        
        return "general"
    
    def get_supported_languages(self) -> List[Dict[str, str]]:
        """Get list of supported languages."""
        return [
            {"code": code, "name": name} 
            for code, name in self.detector.language_codes.items()
            if code in settings.language.supported_languages
        ]


# Global language service instance
language_service = LanguageService()