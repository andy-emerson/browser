//! Writes a CSV file's rows as Parquet or Arrow IPC, for the integration
//! tests' table scenarios (W6; `tests/integration/run.py`), which have no
//! Parquet or Arrow writer of their own.
//!
//! Usage: `table_fixture IN.csv OUT` where OUT ends in `.parquet` (written
//! by the `parquet` crate's Arrow writer, its default row groups) or
//! anything else (an Arrow IPC file, Arrow's file writer). The columns'
//! types are Arrow's CSV inference from the first 1,000 rows, as the
//! browser's own reader infers them (`src/table.md`, "CSV and JSON"). It
//! exits with status 1 and a message on any error.

use std::fs::File;
use std::sync::Arc;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let [_, input, output] = args.as_slice() else {
        eprintln!("usage: table_fixture IN.csv OUT.parquet|OUT.arrow");
        std::process::exit(2);
    };
    if let Err(e) = convert(input, output) {
        eprintln!("table_fixture: {e}");
        std::process::exit(1);
    }
}

fn convert(input: &str, output: &str) -> Result<(), Box<dyn std::error::Error>> {
    let format = arrow_csv::reader::Format::default().with_header(true);
    let (schema, _) = format.infer_schema(File::open(input)?, Some(1000))?;
    let schema = Arc::new(schema);
    let reader = arrow_csv::ReaderBuilder::new(schema.clone()).with_format(format).with_batch_size(65_536).build(File::open(input)?)?;
    if output.ends_with(".parquet") {
        let mut writer = parquet::arrow::ArrowWriter::try_new(File::create(output)?, schema, None)?;
        for batch in reader {
            writer.write(&batch?)?;
        }
        writer.close()?;
    } else {
        let mut writer = arrow_ipc::writer::FileWriter::try_new(File::create(output)?, &schema)?;
        for batch in reader {
            writer.write(&batch?)?;
        }
        writer.finish()?;
    }
    Ok(())
}
