import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ==========================================
# RAG KNOWLEDGE BASE - DOCUMENTS DEFINITION
# ==========================================

# 1. Defect Cause Sheets (Weaving + Yarn + Sizing + Other)
DEFECT_SHEETS = {
    "00300001": {
        "code": "00300001",
        "name": "Broken End",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Warp end breakages that occur when individual warp threads snap and are woven in a broken or missing state.",
        "loom_cause": "Excessive warp tension, poor sizing stretch, abrasive lease rods, or drop wires catching the yarn.",
        "inz_signals": "High Warp Break Count (WPC) and WPD (warp break duration). Also correlates with low beam balance.",
        "corrective_action": "Check warp tension settings on let-off motion, inspect lease rods for burrs, verify sizing stretch percentage (should be 1.0-1.5%), and ensure drop wires are aligned."
    },
    "00300006": {
        "code": "00300006",
        "name": "Starting Mark",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "A dense line of picks (thick place) or spaced out picks (thin place) extending across the width of the fabric, occurring immediately after a loom restart.",
        "loom_cause": "Cloth relaxation during loom stops, brake slippage, or incorrect pick finder and starting RPM settings.",
        "inz_signals": "High stop counts (WPC/WFC), high mechanical/long stops (LNC/LNG2), and RPM deviation.",
        "corrective_action": "Inspect main motor brake for wear, adjust kick-back/starting position angle, ensure pick finder dwell time is minimized, and optimize loom starting RPM profile."
    },
    "00300010": {
        "code": "00300010",
        "name": "Weft Weaving",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Weft yarn failures, short picks, or weft loops appearing inside the fabric structure.",
        "loom_cause": "Low nozzle pressure, worn weft cutters, weft feeder issues, or late nozzle blowing timing.",
        "inz_signals": "High Weft Break Count (WFC) and mending counts (WFMND).",
        "corrective_action": "Verify primary and relay nozzle air pressures, inspect weft cutter blades, check weft brake tension on the accumulator, and calibrate weft insertion timing."
    },
    "00300012": {
        "code": "00300012",
        "name": "Loom Fly",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Loose lint, dust, or yarn fly getting trapped in the shed and woven into the fabric.",
        "loom_cause": "High accumulation of lint on loom guide rails, warp beam, or surrounding atmosphere, and inadequate cleaning.",
        "inz_signals": "High Operator Stops (OSC) for cleaning, or low efficiency combined with high runtime.",
        "corrective_action": "Increase manual loom blowing frequency, check suction system efficiency, inspect traveler cleaner overhead blowers, and clean the warp beam area before set start."
    },
    "00300015": {
        "code": "00300015",
        "name": "Double End",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Two warp threads running through the same drop wire or heald eye, creating a thick line in the warp direction.",
        "loom_cause": "Drawing-in mistake at the staging area, or lease rod bypass during beam gaiting.",
        "inz_signals": "Elevated warp breaks as the double thread creates friction with neighboring warp ends.",
        "corrective_action": "Inspect the heald eye and drop wire threading at the start of the set, verify drawing-in sheet, and adjust lease rods to separate sticky warp ends."
    },
    "00300020": {
        "code": "00300020",
        "name": "Snarl",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Small, curly loops of weft yarn protruding from the fabric surface, caused by yarn twisting back on itself.",
        "loom_cause": "Insufficient weft tension, late insertion timing, or excessive weft yarn twist.",
        "inz_signals": "Frequent weft stops (WFC) and air nozzle pressure drops.",
        "corrective_action": "Increase accumulator weft tension, check tensioner brush ring condition, adjust main nozzle blast duration, and check yarn conditioning/steaming records."
    },
    "00300025": {
        "code": "00300025",
        "name": "Temple Mark",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Damage, pinholes, or distorted warp threads along the fabric selvage (edges).",
        "loom_cause": "Temple ring pins being too sharp/long for the fabric construction, or temple rollers failing to rotate freely.",
        "inz_signals": "Low efficiency (due to edge breaks) or high OS stops for edge repairs.",
        "corrective_action": "Verify temple rollers rotate freely, inspect temple rings for bent or damaged pins, adjust temple height and alignment, and use rubber temple rollers if fabric construction allows."
    },
    "00300030": {
        "code": "00300030",
        "name": "Lashing In",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "A tail of weft yarn pulled back into the shed and woven along with the subsequent pick.",
        "loom_cause": "Selvage cutter failing to cut cleanly, or selvage suction nozzle blocked.",
        "inz_signals": "Weft stops (WFC) or short pick signals on the weft feeler.",
        "corrective_action": "Sharpen or replace selvage cutter blades, clean the selvage suction tube, adjust cutter timing relative to shed closure, and verify suction fan pressure."
    },
    "00300035": {
        "code": "00300035",
        "name": "Loose Warp",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Slack warp ends that do not tense up correctly during shed opening, creating a wavy look.",
        "loom_cause": "Uneven warp beam winding (loose selvage ends) or failure of let-off tension control.",
        "inz_signals": "High warp break counts (WPC) due to slack ends entangling with other threads.",
        "corrective_action": "Check let-off tension controller calibration, check heald frame alignment, inspect the beam selvages for soft spots, and use lease rods to keep threads separated."
    },
    "00300040": {
        "code": "00300040",
        "name": "Float",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Warp or weft threads skipping over multiple intersecting threads, failing to interlace correctly.",
        "loom_cause": "Sticky heald heald frames, slack warp ends, or accumulation of lint/fly inside the shed.",
        "inz_signals": "Warp breaks (WPC) and short mending periods.",
        "corrective_action": "Verify heald frame movement, clean the heald eyes, adjust heald leveling timing, check warp tension, and clean the shed area thoroughly."
    },
    "00300045": {
        "code": "00300045",
        "name": "Thick Place",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "A narrow band of fabric containing higher pick density than specified.",
        "loom_cause": "Slippage in the take-up motion clutch, or incorrect pick finder calibration after a stop.",
        "inz_signals": "High stop frequency followed by immediate pick-finding events.",
        "corrective_action": "Inspect take-up gears and clutch mechanism, check electronic take-up (ETU) motor settings, and calibrate pick finder position."
    },
    "00300050": {
        "code": "00300050",
        "name": "Thin Place",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "A narrow band of fabric containing lower pick density than specified.",
        "loom_cause": "Take-up motion slipping forward, delayed let-off startup, or brake slip on loom start.",
        "inz_signals": "RPM deviation and long mechanical stops.",
        "corrective_action": "Adjust brake release timing, inspect take-up clutch and gears, ensure let-off motor starts in sync with loom start, and inspect main belt tension."
    },
    "00300055": {
        "code": "00300055",
        "name": "Double Pick",
        "type": "Defect Cause Sheet",
        "stage": "WEAVING",
        "description": "Two weft picks woven into the same shed where only one was specified.",
        "loom_cause": "Weft feeler failing to detect a pick presence, or cutter failing to cut weft tail, causing weft to insert twice.",
        "inz_signals": "Late feeler signals or weft accumulator issues.",
        "corrective_action": "Clean and test weft feeler sensitivity, check weft cutter knife, and verify accumulator nozzle timing."
    },
    # Yarn Defects
    "00400001": {
        "code": "00400001",
        "name": "Yarn Slub",
        "type": "Defect Cause Sheet",
        "stage": "YARN",
        "description": "A thick, soft place in the yarn that gets woven into the fabric, disrupting texture.",
        "loom_cause": "Not caused by the loom itself. This is a spinning/yarn quality issue.",
        "inz_signals": "Friction from slubs causes heald eyes to drag, resulting in minor warp break counts (WPC).",
        "corrective_action": "Alert the spinning division, inspect yarn packaging, check yarn clearers on winders, and adjust loom heald guide tension if slubs are frequent."
    },
    # Sizing Defects
    "00500001": {
        "code": "00500001",
        "name": "Size Spot",
        "type": "Defect Cause Sheet",
        "stage": "DYE/SIZE",
        "description": "Hard patches of size mixture baked onto the warp yarn, which can block shed opening.",
        "loom_cause": "Not caused by the loom. Worn squeeze rollers or temperature drops in the size box during warp sizing.",
        "inz_signals": "High warp breaks (WPC) due to hard, sticky yarn spots tearing heald eyes.",
        "corrective_action": "Alert sizing department, check sizing box temperature control, check squeeze roller wear, and verify size viscosity records."
    },
    # Other Defects
    "00600001": {
        "code": "00600001",
        "name": "Oil Stain",
        "type": "Defect Cause Sheet",
        "stage": "OTHER",
        "description": "Black or yellow oil stains on fabric warp or weft.",
        "loom_cause": "Excessive lubrication of heald cams, gears, or oil seal failure on let-off/take-up motions.",
        "inz_signals": "High operator stops (OSC) for fabric wiping.",
        "corrective_action": "Check lubrication amount, inspect heald cam oil shields, replace worn oil seals on let-off/take-up motions, and wipe loom guides."
    }
}

# 2. Loom Condition Interpretation Guides
CONDITION_GUIDES = [
    {
        "title": "Warp Tension Irregularity Guide",
        "type": "Loom Condition Guide",
        "description": "High Warp Break Count (WPC) with low beam balance indicates warp tension irregularity.",
        "details": "When warp tension is too high or fluctuates, individual threads break under shed tension. This correlates with high WPC and WPD. In looms running 24/7, any stop is a real mechanical/quality event.",
        "action": "Calibrate let-off motion, check warp tension settings, inspect lease rods for smooth surfaces, and adjust warp beam balance."
    },
    {
        "title": "Main Motor & Electrical Slippage Guide",
        "type": "Loom Condition Guide",
        "description": "Frequent LNG2 (Long Stop 2) stops with RPM deviation indicate main motor/clutch issues.",
        "details": "RPM deviations directly cause weft insertion errors and starting marks. If the main motor fails to maintain stable speed (as flagged by rpm_deviation), the loom is prone to starting marks and nozzle timing errors.",
        "action": "Inspect main motor drive belt tension, inspect electromagnetic clutch/brake disc gap, and check electrical connection stability."
    },
    {
        "title": "Operator Efficiency & Mending Pattern",
        "type": "Loom Condition Guide",
        "description": "High OS (Operator Stops) count combined with low efficiency indicates operator-related delays.",
        "details": "Looms that run 24/7 are sensitive to how quickly operators repair breaks. High OS stops with long durations indicate slow operator response time, which drops let-off efficiency and can cause heald/warp relaxation starting marks.",
        "action": "Train floor operators on rapid mending, check shift log allocation, and ensure mending tools are readily available."
    }
]

# 3. Article Compatibility Guidelines
COMPATIBILITY_NOTES = [
    {
        "title": "Heavy Construction Article Compatibility",
        "type": "Article Compatibility Guideline",
        "description": "Heavy article constructions (picks_per_inch > 90, e.g., 9851-SS-HS) are highly sensitive to warp tension and RPM stability.",
        "details": "Heavy denim fabrics have high beat-up force. Any drop in RPM or irregularity in warp tension will cause tight/loose warp lines, starting marks, and heald wear. These articles must run on highly stable, high-efficiency looms.",
        "action": "Only allocate heavy articles to looms with recent efficiency > 92% and warp break counts < 8 per set. Calibrate let-off let-back settings."
    },
    {
        "title": "Light Construction selvage Guidelines",
        "type": "Article Compatibility Guideline",
        "description": "Light article constructions (picks_per_inch < 80, e.g., 5521-WO-MD) are highly sensitive to temple marks and selvage lashing.",
        "details": "Selvage edges on light articles can tear easily if temple pins are too sharp. High weft tension can pull edges, causing selvage breaks. Nozzle pressure should be lower to avoid selvage tearing.",
        "action": "Ensure temple pins are set fine, check weft cutter sharpness, and lower relay nozzle pressures by 0.5 bar."
    }
]

# ==========================================
# TF-IDF RAG SEARCH ENGINE
# ==========================================

class LocalRAG:
    def __init__(self):
        self.documents = []
        self.raw_docs = []
        self._build_index()
        
    def _build_index(self):
        # 1. Add defect sheets
        for code, doc in DEFECT_SHEETS.items():
            text = f"{doc['code']} {doc['name']} {doc['type']} {doc['stage']} {doc['description']} {doc['loom_cause']} {doc['inz_signals']} {doc['corrective_action']}"
            self.documents.append(text)
            self.raw_docs.append(doc)
            
        # 2. Add condition guides
        for doc in CONDITION_GUIDES:
            text = f"{doc['title']} {doc['type']} {doc['description']} {doc['details']} {doc['action']}"
            self.documents.append(text)
            self.raw_docs.append(doc)
            
        # 3. Add compatibility notes
        for doc in COMPATIBILITY_NOTES:
            text = f"{doc['title']} {doc['type']} {doc['description']} {doc['details']} {doc['action']}"
            self.documents.append(text)
            self.raw_docs.append(doc)
            
        # 4. Fit TF-IDF Vectorizer
        self.vectorizer = TfidfVectorizer(stop_words='english')
        self.tfidf_matrix = self.vectorizer.fit_transform(self.documents)
        
    def retrieve(self, query: str, limit: int = 3):
        """Retrieves top N documents matching the query."""
        if not query:
            return self.raw_docs[:limit]
            
        query_vec = self.vectorizer.transform([query])
        similarities = cosine_similarity(query_vec, self.tfidf_matrix).flatten()
        top_indices = similarities.argsort()[::-1][:limit]
        
        results = []
        for idx in top_indices:
            # Only include with positive similarity, or fill up if needed
            results.append({
                "document": self.raw_docs[idx],
                "score": float(similarities[idx])
            })
        return results

# Singleton instance of RAG
rag_engine = LocalRAG()

def query_rag_knowledge(top_risk_factors: list, defect_codes: list):
    """
    Retrieves relevant domain knowledge based on SHAP risk factors and defect codes.
    Called conditionally when Grade B is predicted.
    """
    # Build query string from risk factors and defect codes
    risk_query = " ".join(top_risk_factors)
    defect_names = []
    
    # Resolve defect names if possible
    for code in defect_codes:
        if code in DEFECT_SHEETS:
            defect_names.append(DEFECT_SHEETS[code]['name'])
            defect_names.append(DEFECT_SHEETS[code]['description'])
            
    query_str = f"{risk_query} {' '.join(defect_names)} {' '.join(defect_codes)}"
    
    # Clean query string
    query_str = re.sub(r'[^a-zA-Z0-9\s]', ' ', query_str)
    
    # Retrieve top 3 documents
    retrieved = rag_engine.retrieve(query_str, limit=3)
    
    # Format into list of dicts for the agent context
    formatted_results = []
    for item in retrieved:
        doc = item["document"]
        score = item["score"]
        
        if doc.get("type") == "Defect Cause Sheet":
            formatted_results.append({
                "title": f"Defect Sheet: {doc['name']} ({doc['code']})",
                "content": f"Description: {doc['description']}\nLoom Cause: {doc['loom_cause']}\nCorrective Action: {doc['corrective_action']}",
                "score": score
            })
        else:
            formatted_results.append({
                "title": doc.get("title", doc.get("name")),
                "content": doc.get("description", "") + "\n" + doc.get("details", doc.get("action", "")),
                "score": score
            })
            
    return formatted_results

if __name__ == "__main__":
    # Test retrieval
    test_query_risk = ["warp_break_count: avg 18/set", "rpm_deviation: high"]
    test_query_defects = ["00300001", "00300006"]
    
    print("Testing RAG retrieval...")
    results = query_rag_knowledge(test_query_risk, test_query_defects)
    for r in results:
        print(f"\nTitle: {r['title']} (Score: {r['score']:.4f})")
        print(f"Content: {r['content'][:150]}...")
