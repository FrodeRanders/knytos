%% SPDX-License-Identifier: Apache-2.0
-module(counter_client).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2]).

start(normal,[]) ->
    %% Startup must follow counter_service, including its initial 100 calls.
    {ok,Initial} = application:get_env(counter_service,initial),
    Offset = case os:getenv("COUNTER_OFFSET") of
        false -> 0;
        Text -> list_to_integer(Text)
    end,
    Before = Initial + Offset + 5050,
    Before = gen_server:call(counter_worker,get),
    lists:foreach(fun(_) -> gen_server:call(counter_worker,{add,10}) end,lists:seq(1,100)),
    After = Before + 1000,
    After = gen_server:call(counter_worker,get),
    {ok,Pid} = gen_server:start_link({local,?MODULE},?MODULE,After,[]),
    After = gen_server:call(?MODULE,get),
    io:format("counter_client ready dependency=~B total=~B~n",[Before,After]),
    ok = logger:warning("counter_client started"),
    {ok,Pid}.

stop(_) -> ok.
init(Value) -> {ok,Value}.
handle_call(get,_,Value) -> {reply,Value,Value}.
handle_cast(_,Value) -> {noreply,Value}.
handle_info(_,Value) -> {noreply,Value}.
