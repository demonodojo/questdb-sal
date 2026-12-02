use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
#[path = "../../../../../questdb-rust/crates/qdb-server/src/crud.rs"]
mod crud;

fn main() {
    let mut args = std::env::args().skip(1);
    assert_eq!(args.next().as_deref(), Some("serve"));
    let mut data_dir = None;
    let mut bind = None;
    while let Some(flag) = args.next() {
        let value = args.next().expect("missing flag value");
        match flag.as_str() {
            "--data-dir" => data_dir = Some(PathBuf::from(value)),
            "--http-bind" => bind = Some(value),
            _ => panic!("unknown flag: {flag}"),
        }
    }
    let data_dir = data_dir.expect("missing --data-dir");
    let listener = TcpListener::bind(bind.unwrap_or_else(|| "127.0.0.1:19143".into())).unwrap();
    for stream in listener.incoming().flatten() {
        let _ = handle(stream, &data_dir);
    }
}

fn handle(mut stream: TcpStream, data_dir: &std::path::Path) -> std::io::Result<()> {
    let mut line = String::new();
    BufReader::new(stream.try_clone()?).read_line(&mut line)?;
    let target = line.split_ascii_whitespace().nth(1).unwrap_or("/");
    let body = if let Some(query) = target.strip_prefix("/exec?").and_then(decode_query) {
        match crud::execute(data_dir, &query) {
            Ok(result) => {
                let dataset = result
                    .rows
                    .iter()
                    .map(|row| {
                        let values = row.iter().map(scalar_json).collect::<Vec<_>>().join(",");
                        format!("[{values}]")
                    })
                    .collect::<Vec<_>>()
                    .join(",");
                format!(
                    "{{\"row_count\":{},\"dataset\":[{}]}}",
                    result.rows.len(),
                    dataset
                )
            }
            Err(error) => format!("{{\"error\":{:?}}}", error.message),
        }
    } else if target == "/health" {
        "{\"status\":\"ok\"}".into()
    } else {
        "{\"error\":\"bad request\"}".into()
    };
    let status = if body.contains("\"error\"") {
        "400 Bad Request"
    } else {
        "200 OK"
    };
    write!(stream, "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", body.len(), body)
}

fn scalar_json(value: &qdb_types::Scalar) -> String {
    match value {
        qdb_types::Scalar::Null => "null".into(),
        qdb_types::Scalar::Boolean(value) => value.to_string(),
        qdb_types::Scalar::Byte(value) => value.to_string(),
        qdb_types::Scalar::Short(value) => value.to_string(),
        qdb_types::Scalar::Int(value) => value.to_string(),
        qdb_types::Scalar::Long(value)
        | qdb_types::Scalar::Date(value)
        | qdb_types::Scalar::Timestamp(value) => value.to_string(),
        qdb_types::Scalar::Float(value) => value.to_string(),
        qdb_types::Scalar::Double(value) => value.to_string(),
        qdb_types::Scalar::Char(value) => value.to_string(),
        qdb_types::Scalar::Text(value) => format!("{:?}", value),
    }
}

fn decode_query(target: &str) -> Option<String> {
    let value = target
        .split('&')
        .find_map(|part| part.strip_prefix("query="))?;
    let bytes = value.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' {
            let high = *bytes.get(i + 1)?;
            let low = *bytes.get(i + 2)?;
            out.push((hex(high)? << 4) | hex(low)?);
            i += 3;
        } else {
            out.push(if bytes[i] == b'+' { b' ' } else { bytes[i] });
            i += 1;
        }
    }
    String::from_utf8(out).ok()
}
fn hex(b: u8) -> Option<u8> {
    match b {
        b'0'..=b'9' => Some(b - b'0'),
        b'a'..=b'f' => Some(b - b'a' + 10),
        b'A'..=b'F' => Some(b - b'A' + 10),
        _ => None,
    }
}
