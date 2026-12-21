import sys, time
from pathlib import Path
import pandas as pd, pyarrow.parquet as pq
d = Path(sys.argv[1])
pd.read_csv(d/"m1.csv").to_parquet(d/"m1.parquet", row_group_size=100_000)
f = pq.ParquetFile(d/"m1.parquet"); m = f.metadata
print("parquet MB", round((d/"m1.parquet").stat().st_size/2**20,1), "rows", m.num_rows, "row groups", m.num_row_groups,
      "uncompressed MB", round(sum(m.row_group(i).total_byte_size for i in range(m.num_row_groups))/2**20,1))
for _ in range(3):
    t = time.perf_counter(); n = 0
    for b in pq.ParquetFile(d/"m1.parquet").iter_batches(batch_size=50_000): n += len(b.to_pandas())
    print("parquet pass", round(time.perf_counter()-t,2), n)
print(pd.read_parquet(d/"m1.parquet").dtypes.to_dict())
