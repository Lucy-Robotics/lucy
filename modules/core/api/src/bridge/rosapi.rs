pub const NODES: &str = "/rosapi/nodes";
pub const PUBLISHERS: &str = "/rosapi/publishers";
pub const TOPICS_FOR_TYPE: &str = "/rosapi/topics_for_type";

pub fn full_names(endpoints: impl IntoIterator<Item = (String, String)>) -> Vec<String> {
    let mut names: Vec<String> = endpoints
        .into_iter()
        .map(|(namespace, name)| match namespace.trim_end_matches('/') {
            "" => format!("/{name}"),
            namespace => format!("{namespace}/{name}"),
        })
        .collect();
    names.sort();
    names.dedup();
    names
}
