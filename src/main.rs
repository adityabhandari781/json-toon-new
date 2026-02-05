use serde_json::{Value, Map};
use std::fs::File;
use std::io::{BufRead, BufReader, Write};
use std::path::Path;
use clap::{Parser, Subcommand};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

#[derive(Parser)]
#[command(name = "json-toon")]
#[command(about = "Convert JSON to TOON and vice versa", long_about = None)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Convert JSON to TOON
    JsonToToon {
        #[arg(short, long)]
        input: String,
        #[arg(short, long)]
        output: String,
    },
    /// Convert TOON to JSON
    ToonToJson {
        #[arg(short, long)]
        input: String,
        #[arg(short, long)]
        output: String,
    },
}

pub fn json_to_toon<P: AsRef<Path>>(json_path: P, toon_path: P) -> Result<()> {
    let file = File::open(json_path.as_ref())?;
    let reader = BufReader::new(file);
    let data: Value = serde_json::from_reader(reader)?;

    // Validate JSON structure
    let obj = data.as_object().ok_or("JSON must be a top-level object")?;
    
    // Find the first key that contains a list (likely our records)
    let (collection_name, records_val) = obj.iter()
        .find(|(_, v)| v.is_array())
        .ok_or("JSON must contain at least one list field")?;
        
    let records = records_val.as_array().unwrap();

    if records.is_empty() {
        return Err("List must not be empty".into());
    }

    // Extract fields from the first record
    let first_record = records[0].as_object().ok_or("Items must be objects")?;
    let fields: Vec<String> = first_record.keys().cloned().collect();

    let mut output = File::create(toon_path.as_ref())?;

    // Write Header: Collection[size]{field1,field2}:
    writeln!(
        output,
        "{}[{}]{{{}}}:",
        collection_name,
        records.len(),
        fields.join(",")
    )?;

    // Write Records
    for record in records {
        let record_obj = record.as_object().ok_or("All items must be objects")?;
        let row: Vec<String> = fields
            .iter()
            .map(|field| {
                let val = record_obj.get(field).map(|v| v.to_string()).unwrap_or_default();
                // Strip quotes from JSON strings and escape commas
                val.replace("\"", "").replace(",", "\\,")
            })
            .collect();
        
        writeln!(output, " {}", row.join(","))?;
    }

    Ok(())
}

pub fn toon_to_json<P: AsRef<Path>>(toon_path: P, json_path: P) -> Result<Value> {
    let file = File::open(toon_path.as_ref())?;
    let reader = BufReader::new(file);
    let mut lines = reader.lines().filter_map(|l| l.ok()).filter(|l| !l.trim().is_empty());

    // Parse Header
    let header = lines.next().ok_or("Toon file is empty")?;
    
    let bracket_open = header.find('[').ok_or("Invalid header format")?;
    let brace_open = header.find('{').ok_or("Invalid header format")?;
    let brace_close = header.find('}').ok_or("Invalid header format")?;

    let collection_name = header[..bracket_open].trim().to_string();
    let fields_str = &header[brace_open + 1..brace_close];
    let fields: Vec<&str> = fields_str.split(',').collect();

    let mut records = Vec::new();

    for line in lines {
        let trimmed = line.trim();
        let values: Vec<String> = trimmed
            .split(',')
            .map(|v| v.replace("\\,", ","))
            .collect();

        let mut record_map = Map::new();
        for (field, value) in fields.iter().zip(values.iter()) {
            record_map.insert(field.to_string(), Value::String(value.to_string()));
        }
        records.push(Value::Object(record_map));
    }

    let mut result_map = Map::new();
    result_map.insert(collection_name, Value::Array(records));
    let result = Value::Object(result_map);

    let mut output = File::create(json_path.as_ref())?;
    let json_string = serde_json::to_string_pretty(&result)?;
    output.write_all(json_string.as_bytes())?;

    Ok(result)
}

fn main() -> Result<()> {
    let cli = Cli::parse();

    match &cli.command {
        Commands::JsonToToon { input, output } => {
            json_to_toon(input, output)?;
            println!("✅ Converted {} to {}", input, output);
        }
        Commands::ToonToJson { input, output } => {
            toon_to_json(input, output)?;
            println!("✅ Converted {} to {}", input, output);
        }
    }

    Ok(())
}