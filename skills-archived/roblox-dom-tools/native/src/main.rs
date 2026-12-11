use anyhow::{anyhow, bail, Context, Result};
use rbx_dom_weak::WeakDom;
use rbx_types::{Variant, Vector3, NumberRange};
use serde_json::{json, Value};
use std::{collections::BTreeMap, fs::File, io::{self, BufReader}, path::Path};

fn model(path: &str) -> Result<WeakDom> {
    let reader = BufReader::new(File::open(path).context("cannot open model")?);
    match Path::new(path).extension().and_then(|s| s.to_str()) {
        Some("rbxm" | "rbxl") => Ok(rbx_binary::from_reader(reader)?),
        Some("rbxmx" | "rbxlx") => Ok(rbx_xml::from_reader(reader,
            rbx_xml::DecodeOptions::new().property_behavior(rbx_xml::DecodePropertyBehavior::ReadUnknown))?),
        _ => bail!("expected .rbxm/.rbxl/.rbxmx/.rbxlx; network packets and meshes are not model files"),
    }
}

fn decode(path: &str) -> Result<Value> {
    let dom = model(path)?;
    let mut classes = BTreeMap::<String, usize>::new();
    let mut property_types = BTreeMap::<String, usize>::new();
    let mut nodes = Vec::new();
    for node in dom.descendants() {
        if node.referent() == dom.root_ref() { continue; }
        *classes.entry(node.class.to_string()).or_default() += 1;
        let mut properties = BTreeMap::<String, Value>::new();
        for (key, value) in &node.properties {
            *property_types.entry(format!("{:?}", value.ty())).or_default() += 1;
            properties.insert(key.to_string(), serde_json::to_value(value)?);
        }
        nodes.push(json!({"referent":node.referent(), "parent":node.parent(),
            "children":node.children(), "class":node.class.to_string(),
            "name":node.name, "properties":properties}));
    }
    let roots: Vec<Value> = dom.root().children().iter().map(|r| {
        let node = dom.get_by_ref(*r).unwrap();
        json!({"referent":r,"class":node.class.to_string(),"name":node.name})
    }).collect();
    Ok(json!({"schema":"rbx-dom-tools.dom/1", "source":path,
        "rootRef":dom.root_ref(),"roots":roots,"instances":nodes,
        "stats":{"instanceCount":nodes.len(),"classes":classes,"propertyTypes":property_types},
        "reflectionDatabaseVersion":rbx_reflection_database::get()?.version}))
}

fn reflection(request: &Value) -> Result<Value> {
    let db = rbx_reflection_database::get_bundled();
    let name = request["class_name"].as_str().ok_or_else(||anyhow!("class_name required"))?;
    let class = db.classes.get(name).ok_or_else(||anyhow!("class not found in bundled database: {name}"))?;
    let ancestors: Vec<_> = db.superclasses_iter(class).collect();
    if let Some(property) = request["property_name"].as_str() {
        for ancestor in &ancestors {
            if let Some(descriptor) = ancestor.properties.get(property) {
                return Ok(json!({"class":name,"definedIn":ancestor.name,
                    "property":descriptor,"defaultValue":db.find_default_property(class,property),
                    "databaseVersion":db.version}));
            }
        }
        bail!("property not found on class or ancestors: {name}.{property}");
    }
    let mut properties = BTreeMap::new();
    for ancestor in &ancestors {
        for (key, descriptor) in &ancestor.properties {
            properties.entry(*key).or_insert(json!({"definedIn":ancestor.name,"descriptor":descriptor}));
        }
    }
    let offset = request["offset"].as_u64().unwrap_or(0) as usize;
    let limit = (request["limit"].as_u64().unwrap_or(30) as usize).min(200);
    let count = properties.len();
    let page: BTreeMap<_,_> = properties.into_iter().skip(offset).take(limit).collect();
    Ok(json!({"class":name,"superclasses":ancestors.iter().map(|c|c.name).collect::<Vec<_>>(),
        "propertyCount":count,"offset":offset,"properties":page,"databaseVersion":db.version}))
}

fn run(request: Value) -> Result<Value> {
    match request["op"].as_str().unwrap_or("") {
        "decode" => decode(request["path"].as_str().ok_or_else(||anyhow!("path required"))?),
        "reflection" => reflection(&request),
        "database" => {
            let db = rbx_reflection_database::get_bundled();
            if request["export"].as_bool().unwrap_or(false) {
                return Ok(json!({"database":db,"source":"bundled"}));
            }
            let prefix = request["class_prefix"].as_str().unwrap_or("");
            let mut names: Vec<_> = db.classes.keys().filter(|k|k.starts_with(prefix)).copied().collect();
            names.sort_unstable();
            let limit = request["limit"].as_u64().unwrap_or(30).min(200) as usize;
            Ok(json!({"source":"bundled","version":db.version,"classCount":db.classes.len(),
                "enumCount":db.enums.len(),"matchingClassCount":names.len(),
                "classNames":names.into_iter().take(limit).collect::<Vec<_>>()}))
        }
        "types" => {
            let value: Variant = serde_json::from_value(request["value"].clone())
                .context("value does not deserialize as an rbx_types::Variant")?;
            Ok(json!({"valid":true,"variantType":format!("{:?}",value.ty()),"canonicalValue":value}))
        }
        "type_examples" => Ok(json!({"Vector3":Variant::Vector3(Vector3::new(1.0,2.0,3.0)),
            "NumberRange":Variant::NumberRange(NumberRange::new(0.0,1.0)),
            "Bool":Variant::Bool(true),"String":Variant::String("example".to_owned())})),
        _ => bail!("unknown operation"),
    }
}

fn main() {
    let request = serde_json::from_reader(io::stdin());
    let result = match request {
        Ok(request) => run(request),
        Err(error) => Err(error.into()),
    };
    let response = match result {
        Ok(data) => json!({"ok":true,"data":data}),
        Err(error) => json!({"ok":false,"error":format!("{error:#}")}),
    };
    serde_json::to_writer(io::stdout(), &response).unwrap();
}
