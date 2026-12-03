from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from careflow.costs import estimate
parser=argparse.ArgumentParser(description="Multiply explicit workload quantities by supplied rates; no live AWS price lookup")
parser.add_argument("--quantities",required=True,type=Path)
parser.add_argument("--rates",required=True,type=Path)
args=parser.parse_args()
print(json.dumps(estimate(json.loads(args.quantities.read_text()),json.loads(args.rates.read_text())),indent=2))
