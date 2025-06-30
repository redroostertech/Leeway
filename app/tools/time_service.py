import pytz
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from app.tools import BaseTool, tool_registry

logger = logging.getLogger(__name__)


class TimeService(BaseTool):
    """Time and timezone service tool for AI providers"""
    
    name = "get_time"
    description = "Get current time for a specific location or timezone"
    
    def __init__(self):
        # Common city to timezone mappings
        self.city_timezones = {
            # US Cities
            "atlanta": "America/New_York",
            "new york": "America/New_York",
            "los angeles": "America/Los_Angeles",
            "chicago": "America/Chicago",
            "houston": "America/Chicago",
            "phoenix": "America/Phoenix",
            "denver": "America/Denver",
            "seattle": "America/Los_Angeles",
            "miami": "America/New_York",
            "boston": "America/New_York",
            "washington": "America/New_York",
            "dallas": "America/Chicago",
            "san francisco": "America/Los_Angeles",
            "las vegas": "America/Los_Angeles",
            "portland": "America/Los_Angeles",
            "austin": "America/Chicago",
            "nashville": "America/Chicago",
            "orlando": "America/New_York",
            "philadelphia": "America/New_York",
            "detroit": "America/New_York",
            
            # African Cities
            "nairobi": "Africa/Nairobi",
            "lagos": "Africa/Lagos",
            "cairo": "Africa/Cairo",
            "johannesburg": "Africa/Johannesburg",
            "cape town": "Africa/Johannesburg",
            "accra": "Africa/Accra",
            "dar es salaam": "Africa/Dar_es_Salaam",
            "kampala": "Africa/Kampala",
            "kigali": "Africa/Kigali",
            "addis ababa": "Africa/Addis_Ababa",
            "khartoum": "Africa/Khartoum",
            "casablanca": "Africa/Casablanca",
            "algiers": "Africa/Algiers",
            "tunis": "Africa/Tunis",
            "luanda": "Africa/Luanda",
            "kinshasa": "Africa/Kinshasa",
            "abuja": "Africa/Lagos",
            "ibadan": "Africa/Lagos",
            "kaduna": "Africa/Lagos",
            "kano": "Africa/Lagos",
            
            # Middle Eastern Cities
            "riyadh": "Asia/Riyadh",
            "jeddah": "Asia/Riyadh",
            "mecca": "Asia/Riyadh",
            "medina": "Asia/Riyadh",
            "dammam": "Asia/Riyadh",
            "khobar": "Asia/Riyadh",
            "tabuk": "Asia/Riyadh",
            "abha": "Asia/Riyadh",
            "jizan": "Asia/Riyadh",
            "dubai": "Asia/Dubai",
            "abu dhabi": "Asia/Dubai",
            "sharjah": "Asia/Dubai",
            "ajman": "Asia/Dubai",
            "ras al khaimah": "Asia/Dubai",
            "fujairah": "Asia/Dubai",
            "umm al quwain": "Asia/Dubai",
            "doha": "Asia/Qatar",
            "al wakrah": "Asia/Qatar",
            "al khor": "Asia/Qatar",
            "manama": "Asia/Bahrain",
            "muharraq": "Asia/Bahrain",
            "kuwait city": "Asia/Kuwait",
            "salmiya": "Asia/Kuwait",
            "hawally": "Asia/Kuwait",
            "muscat": "Asia/Muscat",
            "salalah": "Asia/Muscat",
            "sohar": "Asia/Muscat",
            "amman": "Asia/Amman",
            "zarqa": "Asia/Amman",
            "irbid": "Asia/Amman",
            "aqaba": "Asia/Amman",
            "jerusalem": "Asia/Jerusalem",
            "tel aviv": "Asia/Jerusalem",
            "haifa": "Asia/Jerusalem",
            "beer sheva": "Asia/Jerusalem",
            "ramallah": "Asia/Gaza",
            "gaza": "Asia/Gaza",
            "bethlehem": "Asia/Gaza",
            "nablus": "Asia/Gaza",
            "beirut": "Asia/Beirut",
            "tripoli": "Asia/Beirut",
            "sidon": "Asia/Beirut",
            "tyre": "Asia/Beirut",
            "damascus": "Asia/Damascus",
            "aleppo": "Asia/Damascus",
            "homs": "Asia/Damascus",
            "latakia": "Asia/Damascus",
            "sanaa": "Asia/Aden",
            "aden": "Asia/Aden",
            "taiz": "Asia/Aden",
            "hodeidah": "Asia/Aden",
            "baghdad": "Asia/Baghdad",
            "basra": "Asia/Baghdad",
            "mosul": "Asia/Baghdad",
            "erbil": "Asia/Baghdad",
            "sulaymaniyah": "Asia/Baghdad",
            "tehran": "Asia/Tehran",
            "mashhad": "Asia/Tehran",
            "isfahan": "Asia/Tehran",
            "tabriz": "Asia/Tehran",
            "shiraz": "Asia/Tehran",
            "kerman": "Asia/Tehran",
            "yazd": "Asia/Tehran",
            "qom": "Asia/Tehran",
            "ankara": "Europe/Istanbul",
            "istanbul": "Europe/Istanbul",
            "izmir": "Europe/Istanbul",
            "bursa": "Europe/Istanbul",
            "antalya": "Europe/Istanbul",
            "adana": "Europe/Istanbul",
            "gaziantep": "Europe/Istanbul",
            "konya": "Europe/Istanbul",
            
            # European Cities
            "london": "Europe/London",
            "paris": "Europe/Paris",
            "berlin": "Europe/Berlin",
            "rome": "Europe/Rome",
            "madrid": "Europe/Madrid",
            "amsterdam": "Europe/Amsterdam",
            "brussels": "Europe/Brussels",
            "vienna": "Europe/Vienna",
            "zurich": "Europe/Zurich",
            "stockholm": "Europe/Stockholm",
            "oslo": "Europe/Oslo",
            "copenhagen": "Europe/Copenhagen",
            "helsinki": "Europe/Helsinki",
            "warsaw": "Europe/Warsaw",
            "prague": "Europe/Prague",
            "budapest": "Europe/Budapest",
            "athens": "Europe/Athens",
            "lisbon": "Europe/Lisbon",
            "dublin": "Europe/Dublin",
            "edinburgh": "Europe/London",
            
            # Asian Cities
            "tokyo": "Asia/Tokyo",
            "beijing": "Asia/Shanghai",
            "shanghai": "Asia/Shanghai",
            "hong kong": "Asia/Hong_Kong",
            "singapore": "Asia/Singapore",
            "seoul": "Asia/Seoul",
            "bangkok": "Asia/Bangkok",
            "manila": "Asia/Manila",
            "jakarta": "Asia/Jakarta",
            "kuala lumpur": "Asia/Kuala_Lumpur",
            "ho chi minh city": "Asia/Ho_Chi_Minh",
            "hanoi": "Asia/Ho_Chi_Minh",
            "phnom penh": "Asia/Phnom_Penh",
            "vientiane": "Asia/Vientiane",
            "yangon": "Asia/Yangon",
            "dhaka": "Asia/Dhaka",
            "kolkata": "Asia/Kolkata",
            "mumbai": "Asia/Kolkata",
            "delhi": "Asia/Kolkata",
            "chennai": "Asia/Kolkata",
            "bangalore": "Asia/Kolkata",
            "hyderabad": "Asia/Kolkata",
            "pune": "Asia/Kolkata",
            "ahmedabad": "Asia/Kolkata",
            "surat": "Asia/Kolkata",
            "jaipur": "Asia/Kolkata",
            "lucknow": "Asia/Kolkata",
            "kanpur": "Asia/Kolkata",
            "nagpur": "Asia/Kolkata",
            "indore": "Asia/Kolkata",
            "thane": "Asia/Kolkata",
            "bhopal": "Asia/Kolkata",
            "visakhapatnam": "Asia/Kolkata",
            "patna": "Asia/Kolkata",
            "vadodara": "Asia/Kolkata",
            "ghaziabad": "Asia/Kolkata",
            "ludhiana": "Asia/Kolkata",
            "agra": "Asia/Kolkata",
            "nashik": "Asia/Kolkata",
            "faridabad": "Asia/Kolkata",
            "meerut": "Asia/Kolkata",
            "rajkot": "Asia/Kolkata",
            "kalyan": "Asia/Kolkata",
            "vasai": "Asia/Kolkata",
            "sterling": "Asia/Kolkata",
            "andhra pradesh": "Asia/Kolkata",
            "arunachal pradesh": "Asia/Kolkata",
            "assam": "Asia/Kolkata",
            "bihar": "Asia/Kolkata",
            "chhattisgarh": "Asia/Kolkata",
            "goa": "Asia/Kolkata",
            "gujarat": "Asia/Kolkata",
            "haryana": "Asia/Kolkata",
            "himachal pradesh": "Asia/Kolkata",
            "jharkhand": "Asia/Kolkata",
            "karnataka": "Asia/Kolkata",
            "kerala": "Asia/Kolkata",
            "madhya pradesh": "Asia/Kolkata",
            "maharashtra": "Asia/Kolkata",
            "manipur": "Asia/Kolkata",
            "meghalaya": "Asia/Kolkata",
            "mizoram": "Asia/Kolkata",
            "nagaland": "Asia/Kolkata",
            "odisha": "Asia/Kolkata",
            "punjab": "Asia/Kolkata",
            "rajasthan": "Asia/Kolkata",
            "sikkim": "Asia/Kolkata",
            "tamil nadu": "Asia/Kolkata",
            "telangana": "Asia/Kolkata",
            "tripura": "Asia/Kolkata",
            "uttar pradesh": "Asia/Kolkata",
            "uttarakhand": "Asia/Kolkata",
            "west bengal": "Asia/Kolkata",
            
            # Australian Cities
            "sydney": "Australia/Sydney",
            "melbourne": "Australia/Melbourne",
            "brisbane": "Australia/Brisbane",
            "perth": "Australia/Perth",
            "adelaide": "Australia/Adelaide",
            "canberra": "Australia/Sydney",
            "darwin": "Australia/Darwin",
            "hobart": "Australia/Hobart",
            
            # Canadian Cities
            "toronto": "America/Toronto",
            "vancouver": "America/Vancouver",
            "montreal": "America/Toronto",
            "calgary": "America/Edmonton",
            "edmonton": "America/Edmonton",
            "ottawa": "America/Toronto",
            "winnipeg": "America/Winnipeg",
            "quebec": "America/Toronto",
            "halifax": "America/Halifax",
            
            # South American Cities
            "sao paulo": "America/Sao_Paulo",
            "rio de janeiro": "America/Sao_Paulo",
            "buenos aires": "America/Argentina/Buenos_Aires",
            "lima": "America/Lima",
            "bogota": "America/Bogota",
            "santiago": "America/Santiago",
            "caracas": "America/Caracas",
            "quito": "America/Guayaquil",
            "la paz": "America/La_Paz",
            "montevideo": "America/Montevideo",
            "asuncion": "America/Asuncion",
            "brasilia": "America/Sao_Paulo",
            "salvador": "America/Bahia",
            "fortaleza": "America/Fortaleza",
            "belo horizonte": "America/Sao_Paulo",
            "manaus": "America/Manaus",
            "curitiba": "America/Sao_Paulo",
            "recife": "America/Recife",
            "porto alegre": "America/Sao_Paulo",
            "belém": "America/Belem",
            "goiania": "America/Sao_Paulo",
            "guarulhos": "America/Sao_Paulo",
            "campinas": "America/Sao_Paulo",
            "nova iguacu": "America/Sao_Paulo",
            "sao goncalo": "America/Sao_Paulo",
            "duque de caxias": "America/Sao_Paulo",
            "sao bernardo do campo": "America/Sao_Paulo",
            "teresopolis": "America/Sao_Paulo",
            "natal": "America/Fortaleza",
            "maceio": "America/Maceio",
            "joao pessoa": "America/Fortaleza",
            "teresina": "America/Fortaleza",
            "campo grande": "America/Campo_Grande",
            "cuiaba": "America/Cuiaba",
            "aracaju": "America/Maceio",
            "vitoria": "America/Sao_Paulo",
            "porto velho": "America/Porto_Velho",
            "boa vista": "America/Boa_Vista",
            "rio branco": "America/Rio_Branco",
            "macapa": "America/Belem",
            "palmas": "America/Araguaina",
        }
        
        # State/Province to timezone mappings
        self.state_timezones = {
            # US States
            "alabama": "America/Chicago",
            "alaska": "America/Anchorage",
            "arizona": "America/Phoenix",
            "arkansas": "America/Chicago",
            "california": "America/Los_Angeles",
            "colorado": "America/Denver",
            "connecticut": "America/New_York",
            "delaware": "America/New_York",
            "florida": "America/New_York",
            "georgia": "America/New_York",
            "hawaii": "Pacific/Honolulu",
            "idaho": "America/Boise",
            "illinois": "America/Chicago",
            "indiana": "America/Indiana/Indianapolis",
            "iowa": "America/Chicago",
            "kansas": "America/Chicago",
            "kentucky": "America/New_York",
            "louisiana": "America/Chicago",
            "maine": "America/New_York",
            "maryland": "America/New_York",
            "massachusetts": "America/New_York",
            "michigan": "America/Detroit",
            "minnesota": "America/Chicago",
            "mississippi": "America/Chicago",
            "missouri": "America/Chicago",
            "montana": "America/Denver",
            "nebraska": "America/Chicago",
            "nevada": "America/Los_Angeles",
            "new hampshire": "America/New_York",
            "new jersey": "America/New_York",
            "new mexico": "America/Denver",
            "new york": "America/New_York",
            "north carolina": "America/New_York",
            "north dakota": "America/Chicago",
            "ohio": "America/New_York",
            "oklahoma": "America/Chicago",
            "oregon": "America/Los_Angeles",
            "pennsylvania": "America/New_York",
            "rhode island": "America/New_York",
            "south carolina": "America/New_York",
            "south dakota": "America/Chicago",
            "tennessee": "America/Chicago",
            "texas": "America/Chicago",
            "utah": "America/Denver",
            "vermont": "America/New_York",
            "virginia": "America/New_York",
            "washington": "America/Los_Angeles",
            "west virginia": "America/New_York",
            "wisconsin": "America/Chicago",
            "wyoming": "America/Denver",
            
            # Canadian Provinces
            "alberta": "America/Edmonton",
            "british columbia": "America/Vancouver",
            "manitoba": "America/Winnipeg",
            "new brunswick": "America/Halifax",
            "newfoundland": "America/St_Johns",
            "nova scotia": "America/Halifax",
            "ontario": "America/Toronto",
            "prince edward island": "America/Halifax",
            "quebec": "America/Toronto",
            "saskatchewan": "America/Regina",
            "northwest territories": "America/Yellowknife",
            "nunavut": "America/Iqaluit",
            "yukon": "America/Whitehorse",
            
            # Middle Eastern Countries
            "saudi arabia": "Asia/Riyadh",
            "united arab emirates": "Asia/Dubai",
            "uae": "Asia/Dubai",
            "qatar": "Asia/Qatar",
            "bahrain": "Asia/Bahrain",
            "kuwait": "Asia/Kuwait",
            "oman": "Asia/Muscat",
            "jordan": "Asia/Amman",
            "israel": "Asia/Jerusalem",
            "palestine": "Asia/Gaza",
            "lebanon": "Asia/Beirut",
            "syria": "Asia/Damascus",
            "yemen": "Asia/Aden",
            "iraq": "Asia/Baghdad",
            "iran": "Asia/Tehran",
            "turkey": "Europe/Istanbul",
        }
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute the time service tool"""
        try:
            location = kwargs.get("location", "").strip().lower()
            
            if not location:
                return {
                    "success": False,
                    "error": "Location parameter is required",
                    "example": "Use 'location': 'Atlanta' or 'location': 'America/New_York'"
                }
            
            # Try to find timezone for the location
            timezone_name = self._get_timezone_for_location(location)
            
            if not timezone_name:
                return {
                    "success": False,
                    "error": f"Unknown location: {location}",
                    "suggestions": self._get_similar_locations(location)
                }
            
            # Get current time in the timezone
            current_time = self._get_current_time(timezone_name)
            
            return {
                "success": True,
                "location": location,
                "timezone": timezone_name,
                "current_time": current_time["formatted"],
                "current_time_24h": current_time["formatted_24h"],
                "current_date": current_time["date"],
                "day_of_week": current_time["day_of_week"],
                "utc_offset": current_time["utc_offset"],
                "is_dst": current_time["is_dst"]
            }
            
        except Exception as e:
            logger.error(f"Error in time service: {e}")
            return {
                "success": False,
                "error": f"Failed to get time for location: {str(e)}"
            }
    
    def get_schema(self) -> Dict[str, Any]:
        """Get the JSON schema for this tool"""
        return {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City name, state/province, or timezone name (e.g., 'Atlanta', 'Georgia', 'America/New_York')"
                }
            },
            "required": ["location"]
        }
    
    def _get_timezone_for_location(self, location: str) -> Optional[str]:
        """Get timezone for a given location"""
        # First check if it's already a valid timezone
        try:
            pytz.timezone(location)
            return location
        except pytz.exceptions.UnknownTimeZoneError:
            pass
        
        # Check city mappings
        if location in self.city_timezones:
            return self.city_timezones[location]
        
        # Check state/province mappings
        if location in self.state_timezones:
            return self.state_timezones[location]
        
        # Try partial matches for cities
        for city, timezone in self.city_timezones.items():
            if location in city or city in location:
                return timezone
        
        # Try partial matches for states
        for state, timezone in self.state_timezones.items():
            if location in state or state in location:
                return timezone
        
        return None
    
    def _get_current_time(self, timezone_name: str) -> Dict[str, Any]:
        """Get current time in the specified timezone"""
        tz = pytz.timezone(timezone_name)
        now = datetime.now(tz)
        
        return {
            "formatted": now.strftime("%I:%M %p"),  # 12-hour format
            "formatted_24h": now.strftime("%H:%M"),  # 24-hour format
            "date": now.strftime("%B %d, %Y"),  # Full date
            "day_of_week": now.strftime("%A"),  # Day name
            "utc_offset": now.strftime("%z"),  # UTC offset
            "is_dst": tz.dst(now) != tz.utcoffset(now)  # Daylight saving time
        }
    
    def _get_similar_locations(self, location: str) -> List[str]:
        """Get similar location suggestions"""
        suggestions = []
        
        # Find cities that contain the search term
        for city in self.city_timezones.keys():
            if location in city and len(suggestions) < 5:
                suggestions.append(city.title())
        
        # Find states that contain the search term
        for state in self.state_timezones.keys():
            if location in state and len(suggestions) < 8:
                suggestions.append(state.title())
        
        return suggestions


# Register the tool
time_service = TimeService()
tool_registry.register(time_service) 